"""Public scoreboard adapter. Unsupported/missing values remain unavailable."""
import concurrent.futures as cf
import datetime as dt
import json,re,time,urllib.request,urllib.parse,urllib.error
from zoneinfo import ZoneInfo
from .model import event_key,valid

UTC=dt.timezone.utc
TZ=ZoneInfo("Europe/Brussels")
BASE="https://site.api.espn.com/apis/site/v2/sports"
LEAGUES=[
 ("football","soccer","eng.1","Premier League"),("football","soccer","eng.2","Championship"),
 ("football","soccer","esp.1","La Liga"),("football","soccer","ger.1","Bundesliga"),
 ("football","soccer","ita.1","Serie A"),("football","soccer","fra.1","Ligue 1"),
 ("football","soccer","ned.1","Eredivisie"),("football","soccer","bel.1","Belgian Pro League"),
 ("football","soccer","por.1","Primeira Liga"),("football","soccer","sco.1","Scottish Premiership"),
 ("football","soccer","usa.1","MLS"),("football","soccer","tur.1","Süper Lig"),
 ("football","soccer","ksa.1","Saudi Pro League"),("football","soccer","uefa.champions","UEFA Champions League"),
 ("football","soccer","uefa.europa","UEFA Europa League"),
 ("basketball","basketball","nba","NBA"),("basketball","basketball","wnba","WNBA"),
 ("basketball","basketball","mens-college-basketball","NCAA Men's Basketball"),
 ("basketball","basketball","womens-college-basketball","NCAA Women's Basketball"),
 ("hockey","hockey","nhl","NHL"),("baseball","baseball","mlb","MLB"),
 ("american-football","football","nfl","NFL"),("american-football","football","college-football","College Football"),
]
def now_iso():return dt.datetime.now(UTC).isoformat(timespec="seconds")
def iso_date(value):
    return dt.datetime.fromisoformat(value.replace("Z","+00:00")).astimezone(UTC).isoformat(timespec="seconds")
def request(url,headers=None):
    """Bounded single-source request with gentle retries. No keys required."""
    old=None
    for attempt in range(2):
        try:
            req=urllib.request.Request(url,headers={"User-Agent":"MatchMetricAI/1.0 (sports analytics; conservative polling)","Accept":"application/json",**(headers or {})})
            with urllib.request.urlopen(req,timeout=18) as response:
                raw=response.read(12_000_001)
                if len(raw)>12_000_000: raise ValueError("response exceeds limit")
                return json.loads(raw)
        except (OSError,ValueError,urllib.error.HTTPError) as ex:
            old=ex
            if isinstance(ex,urllib.error.HTTPError) and ex.code in (401,403,404,429):break
            if attempt==0:time.sleep(.7)
    raise RuntimeError(f"{type(old).__name__}: {str(old)[:120]}")
def parse_score(v):
    try:
        # Never pass blank string, null or a scheduled score as a completed result.
        if v is None or v=="":return None
        n=float(v)
        if n<0 or not n.is_integer():return None
        return int(n)
    except (TypeError,ValueError):return None
def decimal(v):
    # ESPN moneyline prices are generally US format with an explicit sign.
    if isinstance(v,str) and re.fullmatch(r"[+-]\d{2,6}",v.strip()):
        x=int(v)
        return round(1+x/100 if x>0 else 1+100/abs(x),4) if x else None
    return None
def extract_quote(c):
    for o in c.get("odds",[]) or []:
        provider=(o.get("provider") or {}).get("name")
        obj=o.get("moneyline") or {}
        # Only explicit named side/price fields; never synthesize odds from model probabilities.
        prices={}
        for s in ("home","away","draw"):
            p=(obj.get(s) or {})
            if not isinstance(p,dict):continue
            val=(p.get("close") or {}).get("odds") if isinstance(p.get("close"),dict) else p.get("odds")
            dec=decimal(val)
            if dec:prices[s]={"decimal":dec,"american":val}
        if provider and prices:return {"provider":provider,"prices":prices,"observed_at":now_iso(),"market":"result","note":"Provider-reported price; may not be current or available in your region."}
    return None
def parse_event(event, league):
    sport,_,code,label=league
    try:
        c=event["competitions"][0]
        participants={x["homeAway"]:x for x in c["competitors"]}
        h,a=participants["home"],participants["away"]
        if not h.get("team") or not a.get("team"):return None
        start=iso_date(c.get("date") or event["date"])
        status=(c.get("status") or event.get("status") or {}).get("type",{})
        detail=" ".join(str(status.get(k,"")) for k in ("name","description","detail","shortDetail")).lower()
        # Football full-time markets use regulation time only; reject extra time / shootout / abandoned fixtures.
        if sport=="football" and any(w in detail for w in ("penalt","aet","extra time","shootout","after extra")):return None
        if status.get("completed") and status.get("state")=="post" and not any(w in detail for w in ("cancel","postpon","abandon","forfeit","suspend")):
            hs,as_=parse_score(h.get("score")),parse_score(a.get("score"))
            if hs is None or as_ is None:return None
            state="final"
        elif status.get("state")=="pre" and not any(w in detail for w in ("cancel","postpon","abandon","suspend","tbd")):
            hs=as_=None; state="scheduled"
        else:return None
        home=h["team"];away=a["team"]
        url=next((x.get("href") for x in event.get("links",[]) if x.get("href","").startswith("https://www.espn.")),None)
        return {"id":str(event["id"]),"sport":sport,"league":code,"league_name":label,"start":start,"status":state,
            "home_id":str(home["id"]),"away_id":str(away["id"]),"home":home.get("displayName") or home.get("name"),
            "away":away.get("displayName") or away.get("name"),"home_score":hs,"away_score":as_,
            "source":"ESPN public scoreboard","source_url":url or f"{BASE}/{league[1]}/{code}/scoreboard",
            "quote":extract_quote(c) if state=="scheduled" else None}
    except (KeyError,IndexError,TypeError,ValueError):return None
def scoreboard(league,start,end):
    sport,category,code,label=league
    dates=start.strftime("%Y%m%d") if start==end else start.strftime("%Y%m%d")+"-"+end.strftime("%Y%m%d")
    url=f"{BASE}/{category}/{code}/scoreboard?"+urllib.parse.urlencode({"dates":dates,"limit":1000,"groups":50} if "college" in code else {"dates":dates,"limit":1000})
    result=request(url)
    if not isinstance(result.get("events"),list):raise RuntimeError("scoreboard did not return events list")
    events=[e for x in result["events"] if (e:=parse_event(x,league)) is not None]
    return events,url,len(result["events"])
def get_news(league):
    _,cat,code,label=league
    url=f"{BASE}/{cat}/{code}/news?limit=20"; result=request(url)
    articles=[]
    for a in result.get("articles",[]):
        title=a.get("headline")
        link=((a.get("links") or {}).get("web") or {}).get("href")
        published=a.get("published") or a.get("lastModified")
        if title and link and link.startswith("https://") and published:
            articles.append({"headline":str(title)[:200],"url":link,"published":published,"source":"ESPN news"})
    return articles
def gather(history, today, bootstrap_days=84):
    """Use bounded date windows. Refresh last four days and tomorrow; cache finals only."""
    saved={event_key(e):e for e in history if valid(e)}
    league_counts={l[2]:sum(e["league"]==l[2] for e in saved.values()) for l in LEAGUES}
    jobs=[]
    for league in LEAGUES:
        # A league with no games in the recent window may be in off-season; bootstrap only once per state.
        coverage=bootstrap_days if not history else 4
        if league_counts[league[2]]<20 and dt.date.today().day==1:coverage=bootstrap_days
        start=today-dt.timedelta(days=coverage)
        step=7 if "college" in league[2] else 14
        while start<=today+dt.timedelta(days=1):
            end=min(start+dt.timedelta(days=step-1),today+dt.timedelta(days=1))
            jobs.append((league,start,end))
            start=end+dt.timedelta(days=1)
    events={};stats={l[2]:{"name":l[3],"sport":l[0],"ok":0,"errors":0,"events":0,"last_error":None,"today_ok":False} for l in LEAGUES}
    with cf.ThreadPoolExecutor(max_workers=4) as pool:
        future={pool.submit(scoreboard,*j):j for j in jobs}
        for f in cf.as_completed(future):
            league,s,e=future[f]; row=stats[league[2]]
            try:
                result,url,count=f.result()
                row["ok"]+=1; row["events"]+=len(result)
                if s<=today<=e:row["today_ok"]=True
                if count>=1000:row["last_error"]="Provider response capped; coverage incomplete"
                for match in result:events[event_key(match)]=match
            except Exception as ex:
                row["errors"]+=1; row["last_error"]=str(ex)[:180]
    for k,e in events.items():
        if valid(e):saved[k]=e
    # Keep one rolling year to retain useful H2H and bound storage. Exclude future-dated finals.
    cutoff=today-dt.timedelta(days=365)
    hist=sorted((e for e in saved.values() if cutoff.isoformat()<=e["start"][:10]<=today.isoformat()),key=lambda e:e["start"])
    current=dt.datetime.now(UTC)
    upcoming=[e for e in events.values() if e["status"]=="scheduled" and dt.datetime.fromisoformat(e["start"])>current and dt.datetime.fromisoformat(e["start"]).astimezone(TZ).date()==today]
    news={}
    active={e["league"] for e in upcoming}
    with cf.ThreadPoolExecutor(max_workers=3) as pool:
        todo={pool.submit(get_news,l):l for l in LEAGUES if l[2] in active}
        for f in cf.as_completed(todo):
            l=todo[f]
            try:news[l[2]]=f.result()
            except Exception:news[l[2]]=[]
    return hist,sorted(upcoming,key=lambda e:e["start"]),stats,news
def match_news(e,news):
    names=[str(e[s]).lower().strip() for s in ("home","away")]
    out=[]
    for n in news.get(e["league"],[]):
        if any(len(s)>3 and s in n["headline"].lower() for s in names):out.append(n)
    return out[:5]
