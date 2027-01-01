"""Public scoreboard adapter. Unsupported/missing values remain unavailable."""
import concurrent.futures as cf
import datetime as dt
import gzip,json,re,time,urllib.request,urllib.parse,urllib.error
from zoneinfo import ZoneInfo
from .model import event_key,valid
from .identity import family, moment, same_fixture

UTC=dt.timezone.utc
TZ=ZoneInfo("Europe/Brussels")
BASE="https://site.api.espn.com/apis/site/v2/sports"
LEAGUES=[
 ("football","soccer","eng.1","Premier League"),("football","soccer","eng.2","Championship"),
 ("football","soccer","eng.3","League One"),("football","soccer","eng.4","League Two"),("football","soccer","eng.5","National League"),
 ("football","soccer","eng.fa","FA Cup"),("football","soccer","eng.league_cup","EFL Cup"),
 ("football","soccer","esp.2","Segunda División"),("football","soccer","ita.2","Serie B"),("football","soccer","fra.2","Ligue 2"),
 ("football","soccer","ned.2","Eerste Divisie"),("football","soccer","por.2","Liga Portugal 2"),
 ("football","soccer","sco.2","Scottish Championship"),("football","soccer","aus.1","A-League Men"),
 ("football","soccer","ind.1","Indian Super League"),("football","soccer","mex.1","Liga MX"),
 ("football","soccer","arg.1","Argentine Primera División"),("football","soccer","bra.1","Brazil Série A"),
 ("football","soccer","gre.1","Greek Super League"),("football","soccer","sui.1","Swiss Super League"),
 ("football","soccer","aut.1","Austrian Bundesliga"),("football","soccer","den.1","Danish Superliga"),
 ("football","soccer","nor.1","Eliteserien"),("football","soccer","swe.1","Allsvenskan"),
 ("football","soccer","jpn.1","J1 League"),("football","soccer","kor.1","K League 1"),
 ("football","soccer","uefa.europa.conf","UEFA Conference League"),
 ("football","soccer","esp.1","La Liga"),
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
    return moment(value).isoformat(timespec="seconds")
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
            if isinstance(ex,urllib.error.HTTPError) and ex.code in (400,401,403,404,429):
                old=RuntimeError(f"HTTP {ex.code}: provider request rejected")
                break
            if attempt==0:time.sleep(.7)
    raise RuntimeError(f"{type(old).__name__}: {str(old)[:120]}")
def parse_score(v):
    try:
        # Never pass blank string, null or a scheduled score as a completed result.
        if v is None or v=="" or isinstance(v,bool):return None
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
        if not isinstance(o,dict):continue
        provider_obj=o.get("provider") or {};obj=o.get("moneyline") or {}
        if not isinstance(provider_obj,dict) or not isinstance(obj,dict):continue
        provider=provider_obj.get("name")
        # Only explicit named side/price fields; never synthesize odds from model probabilities.
        prices={}
        for s in ("home","away","draw"):
            p=(obj.get(s) or {})
            if not isinstance(p,dict):continue
            val=(p.get("close") or {}).get("odds") if isinstance(p.get("close"),dict) else p.get("odds")
            dec=decimal(val)
            if dec:prices[s]={"decimal":dec,"american":val}
        if provider and prices:return {"provider":provider,"prices":prices,"observed_at":None,"retrieved_at":now_iso(),"market":"result","note":"Provider-reported price; source update timestamp unknown."}
    return None
def parse_event(event, league):
    sport,_,code,label=league
    try:
        c=event["competitions"][0]
        participants={x["homeAway"]:x for x in c["competitors"] if isinstance(x,dict) and x.get("homeAway") in ("home","away")}
        h,a=participants["home"],participants["away"]
        if not h.get("team") or not a.get("team"):return None
        start=iso_date(c.get("date") or event["date"])
        status=(c.get("status") or event.get("status") or {}).get("type",{})
        detail=" ".join(str(status.get(k,"")) for k in ("name","description","detail","shortDetail")).lower()
        # Football full-time markets use regulation time only; reject extra time / shootout / abandoned fixtures.
        if sport=="football" and any(w in detail for w in ("penalt","aet","extra time","shootout","after extra")):return None
        if status.get("completed") is True and status.get("state")=="post" and not any(w in detail for w in ("cancel","postpon","abandon","forfeit","suspend")):
            hs,as_=parse_score(h.get("score")),parse_score(a.get("score"))
            if hs is None or as_ is None or (hs==as_ and sport not in ("football","american-football")):return None
            if moment(start)>=dt.datetime.now(UTC):return None
            state="final"
        elif status.get("state")=="in" and not any(w in detail for w in ("cancel","postpon","abandon","suspend","forfeit")):
            hs,as_=parse_score(h.get("score")),parse_score(a.get("score"))
            state="live"
        elif status.get("state")=="pre" and not any(w in detail for w in ("cancel","postpon","abandon","suspend","tbd","forfeit")):
            hs=as_=None; state="scheduled"
        elif any(w in detail for w in ("cancel","postpon","abandon","forfeit","suspend")):
            hs=as_=None;state="inactive"
        else:return None
        home=h["team"];away=a["team"]
        if not (home.get("id") and away.get("id") and home["id"]!=away["id"] and (home.get("displayName") or home.get("name")) and (away.get("displayName") or away.get("name"))):return None
        url=next((x.get("href") for x in (event.get("links") or []) if isinstance(x,dict) and safe_url(x.get("href"),{"www.espn.com","www.espn.co.uk","espn.com"})),None)
        return {"id":str(event["id"]),"sport":sport,"league":code,"league_name":label,"start":start,"status":state,
            "home_id":str(home["id"]),"away_id":str(away["id"]),"home":home.get("displayName") or home.get("name"),
            "away":away.get("displayName") or away.get("name"),"home_score":hs,"away_score":as_,
            "source":"ESPN public scoreboard","source_url":url or f"{BASE}/{league[1]}/{code}/scoreboard",
            "quote":extract_quote(c) if state=="scheduled" else None,"neutral":c.get("neutralSite") is True,
            "status_detail":str(status.get("shortDetail") or status.get("detail") or "")[:100]}
    except (KeyError,IndexError,TypeError,ValueError,AttributeError):return None
def safe_url(url,hosts):
    if not isinstance(url,str):return False
    try:
        p=urllib.parse.urlsplit(url)
        return p.scheme=="https" and p.hostname in hosts and not p.username and not p.password and p.port in (None,443)
    except ValueError:return False
def scoreboard(league,start,end):
    sport,category,code,label=league
    dates=start.strftime("%Y%m%d") if start==end else start.strftime("%Y%m%d")+"-"+end.strftime("%Y%m%d")
    url=f"{BASE}/{category}/{code}/scoreboard?"+urllib.parse.urlencode({"dates":dates,"limit":500,"groups":50} if "college" in code else {"dates":dates,"limit":500})
    try:result=request(url)
    except RuntimeError as ex:
        if "HTTP 400" not in str(ex):raise
        url=f"{BASE}/{category}/{code}/scoreboard?"+urllib.parse.urlencode({"dates":dates,"limit":100,"groups":50} if "college" in code else {"dates":dates})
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
        if title and link and safe_url(link,{"www.espn.com","espn.com","www.espn.co.uk"}) and published:
            try:
                timestamp=moment(published)
                if dt.datetime.now(UTC)-dt.timedelta(days=7)<=timestamp<=dt.datetime.now(UTC):
                    articles.append({"headline":str(title)[:200],"url":link,"published":published,"source":"ESPN news"})
            except (TypeError,ValueError):continue
    return articles
def merge_schedule(events, primary, rows):
    """Replace only corroborated fixtures, not the entire primary slate."""
    events=dict(events)
    originals=[v for v in events.values() if v["league"]==primary and v["status"]=="scheduled"]
    for match in rows:
        other=next((x for x in originals if same_fixture(match,x)),None)
        if other:
            events.pop(event_key(other),None)
            if match["status"]=="scheduled" and other.get("quote"):match={**match,"quote":other["quote"]}
        events[event_key(match)]=match
    return events

def forecast_window(e,today,now):
    """Evening run can freeze early next-day events that midnight might miss."""
    start=moment(e["start"]).astimezone(TZ);local=now.astimezone(TZ)
    return e["status"]=="scheduled" and start>local and (start.date()==today or
        (local.hour>=18 and start.date()==today+dt.timedelta(days=1) and start.hour<6))

def gather(history, today, queried=None, quick=False, history_budget=None):
    """Single-day scoreboard calls; cached older dates and bounded catch-up.
    Separate current slate retrieval from historical collection: historical date ranges
    are not universally supported. No bypass of access restrictions.
    """
    queried=queried or {}
    saved={event_key(e):e for e in history if valid(e)}
    events={};stats={l[2]:{"name":l[3],"sport":l[0],"ok":0,"errors":0,"events":0,"last_error":None,"today_ok":False} for l in LEAGUES}
    blocked=set()
    yesterday=today-dt.timedelta(days=1)
    def collect(jobs):
        with cf.ThreadPoolExecutor(max_workers=3) as pool:
            future={pool.submit(scoreboard,l,d,d):(l,d) for l,d in jobs}
            for f in cf.as_completed(future):
                league,d=future[f];row=stats[league[2]]
                try:
                    result,url,count=f.result()
                    row["ok"]+=1;row["events"]+=len(result)
                    if d==today:row["today_ok"]=True
                    if (count==100 or count>=500) and "college" in league[2]:row["last_error"]="Provider response capped; coverage incomplete"
                    if d<yesterday:queried[league[2]+":"+d.isoformat()]="capped" if (count==100 or count>=500) and "college" in league[2] else "complete"
                    for match in result:events[event_key(match)]=match
                except Exception as ex:
                    row["errors"]+=1;row["last_error"]=str(ex)[:180]
                    if "HTTP 403" in str(ex) or "HTTP 429" in str(ex) or "HTTP 401" in str(ex) or "HTTP 404" in str(ex):blocked.add(league[2])
    collect([(l,d) for l in LEAGUES for d in (today,yesterday)])
    if dt.datetime.now(TZ).hour>=18:
        collect([(l,today+dt.timedelta(days=1)) for l in LEAGUES if l[2] not in blocked])
    now=dt.datetime.now(UTC)
    active={e["league"] for e in events.values() if e["status"]=="scheduled" and dt.datetime.fromisoformat(e["start"])>now and dt.datetime.fromisoformat(e["start"]).astimezone(TZ).date()==today}

    # Prefer independently published full-season league schedule when primary history is cold.
    # Do not publish duplicate provider events for the same league.
    for primary,code,label,sport,fun in [
        ("nba","nba:league","NBA","basketball",fetch_nba),
        ("nhl","nhl:league","NHL","hockey",fetch_nhl),
    ]:
        n=sum(e["league"]==primary for e in saved.values())
        # NHL canonical feed remains preferred once active; NBA only when primary history cold.
        if primary=="nba" and n>=100 and stats[primary]["today_ok"]:continue
        row={"name":label+" (league schedule)","sport":sport,"ok":0,"errors":0,"events":0,"last_error":None,"today_ok":False}
        stats[code]=row
        try:
            rows=fun(today,not any(e["league"]==code for e in saved.values()))
            real=[e for e in rows if valid(e)]
            row.update({"ok":1,"events":len(rows),"today_ok":True})
            if len(real)>=30 or any(e["league"]==code for e in saved.values()):
                # Keep both raw final reports for audit; prefer league schedule for
                # current fixtures, supplement quote/news with exact ESPN match.
                events=merge_schedule(events,primary,rows)
                if not any(v["league"]==primary and v["status"]=="scheduled" for v in events.values()):active.discard(primary)
            else:
                row["last_error"]="League schedule returned insufficient historical finals; ESPN retained."
        except Exception as ex:row.update({"errors":1,"last_error":str(ex)[:180]})

    # Use most recent missing days first for today's leagues. Cache older successfully
    # queried days; avoid high-volume multi-day requests and do not retry access denials.
    budget=(40 if quick else 210) if history_budget is None else history_budget
    jobs=[]
    active_leagues=[l for l in LEAGUES if l[2] in active and l[2] not in blocked]
    rest=[l for l in LEAGUES if l[2] not in active and l[2] not in blocked]
    existing=list({**saved,**{k:v for k,v in events.items() if valid(v)}}.values())
    cold=[]
    for l in active_leagues:
        if l[0]!="football":continue
        fixture_teams={e[side+"_id"] for e in events.values() if e["league"]==l[2] and forecast_window(e,today,now) for side in ("home","away")}
        counts={t:sum(x["league"]==l[2] and t in (x["home_id"],x["away_id"]) for x in existing) for t in fixture_teams}
        if counts and min(counts.values())<7:cold.append(l)
    cold.sort(key=lambda l:-sum(e["league"]==l[2] and forecast_window(e,today,now) for e in events.values()))
    # Try a bounded range for cold football feeds. Some providers ignore the
    # range; never claim it provides complete daily coverage. Keep the date
    # cache separate from single-day requests, and accept only verified finals.
    if budget:
        for l in cold[:8]:
            token=l[2]+":range:"+today.isoformat()
            if queried.get(token):continue
            queried[token]="attempted"
            try:
                lo=today-dt.timedelta(days=42);hi=yesterday
                result,_,count=scoreboard(l,lo,hi)
                finals=[e for e in result if valid(e) and lo<=moment(e["start"]).astimezone(TZ).date()<=hi]
                stats[l[2]]["range_finals"]=len(finals)
                for e in finals:events[event_key(e)]=e
            except Exception as ex:
                stats[l[2]]["range_error"]=str(ex)[:120]
                if any(c in str(ex) for c in ("HTTP 401","HTTP 403","HTTP 429")):blocked.add(l[2])
    for age in range(2,43):
        for l in cold:
            d=today-dt.timedelta(days=age)
            if queried.get(l[2]+":"+d.isoformat()):continue
            if len(jobs)<budget*2//3:jobs.append((l,d))
        if len(jobs)>=budget*2//3:break
    for age in range(2,57):
        for l in active_leagues:
            depth=56 if l[0] in ("football","american-football") else 28
            if age>depth:continue
            d=today-dt.timedelta(days=age)
            if age>4 and queried.get(l[2]+":"+d.isoformat()):continue
            if len(jobs)<budget and (l,d) not in jobs:jobs.append((l,d))
        if len(jobs)>=budget:break
    for age in range(2,8):
        for l in rest:
            d=today-dt.timedelta(days=age)
            if age>4 and queried.get(l[2]+":"+d.isoformat()):continue
            if len(jobs)<budget and (l,d) not in jobs:jobs.append((l,d))
    # Small batches allow provider errors to stop subsequent calls.
    for i in range(0,len(jobs),20):
        collect([(l,d) for l,d in jobs[i:i+20] if l[2] not in blocked])
        time.sleep(.25)

    for league in OPEN_LEAGUES:
        sport,code,label=league;stats[code]={"name":label,"sport":sport,"ok":0,"errors":0,"events":0,"last_error":None,"today_ok":False}
        try:
            rows=fetch_openliga(league,today)
            stats[code].update({"ok":1,"events":len(rows),"today_ok":True})
            for match in rows:events[event_key(match)]=match
        except Exception as ex:
            stats[code].update({"errors":1,"last_error":str(ex)[:180]})
    for primary,code,label,zone in OPENFOOTBALL:
        if stats.get(primary,{}).get("today_ok"):continue
        row={"name":label+" (openfootball)","sport":"football","ok":0,"errors":0,"events":0,"last_error":None,"today_ok":False}
        stats[code]=row
        try:
            rows=fetch_openfootball(code,label,zone,today)
            row.update({"ok":1,"events":len(rows),"today_ok":True})
            for match in rows:events[event_key(match)]=match
        except Exception as ex:row.update({"errors":1,"last_error":str(ex)[:180]})
    for k,e in events.items():
        if valid(e) and moment(e["start"])<dt.datetime.now(UTC):saved[k]=e
    cutoff=today-dt.timedelta(days=365)
    hist=sorted((e for e in saved.values() if cutoff.isoformat()<=e["start"][:10]<=today.isoformat() and moment(e["start"])<dt.datetime.now(UTC)),key=lambda e:e["start"])
    current=dt.datetime.now(UTC)
    upcoming=[e for e in events.values() if forecast_window(e,today,current)]
    news={};active={family(e["league"]) for e in upcoming}
    with cf.ThreadPoolExecutor(max_workers=3) as pool:
        todo={pool.submit(get_news,l):l for l in LEAGUES if l[2] in active and l[2] not in blocked}
        for f in cf.as_completed(todo):
            l=todo[f]
            try:news[l[2]]=f.result()
            except Exception:news[l[2]]=[]
    queried={k:v for k,v in queried.items() if k[-10:]>=cutoff.isoformat()}
    # All-leagues scoreboard is discovery-only because many events lack a
    # reliable competition code. It must not be used as a model training league.
    found={str(e["id"]) for e in events.values() if e.get("source","").startswith("ESPN") and e["sport"]=="football"}
    extra=[];code="espn:all";stats[code]={"name":"ESPN all football fixtures (discovery)","sport":"football","ok":0,"errors":0,"events":0,"last_error":None,"today_ok":False}
    for day in (today,yesterday):
        row=stats[code]
        try:
            url=f"{BASE}/soccer/all/scoreboard?"+urllib.parse.urlencode({"dates":day.strftime("%Y%m%d"),"limit":500})
            data=request(url)
            if not isinstance(data.get("events"),list):raise ValueError("Missing discovery events")
            if day==today:row["today_ok"]=True
            row["ok"]+=1
            if len(data["events"])>=500:row["last_error"]="Provider response capped; coverage incomplete"
            for raw in data["events"]:
                if not isinstance(raw,dict):continue
                if str(raw.get("id")) in found:continue
                season=raw.get("season") or {};slug=str(season.get("slug") or "") if isinstance(season,dict) else ""
                label=re.sub(r"^\d{4}(?:-\d{2,4})?-","",slug).replace("-"," ").title()[:100] or "Competition not identified"
                e=parse_event(raw,("football","soccer","all",label))
                if not e:continue
                e.update({"league":"espn:all","reason":"Discovered football fixture; exact competition/model not yet verified."})
                if moment(e["start"]).astimezone(TZ).date()==today:
                    extra.append(e);found.add(str(e["id"]));row["events"]+=1
        except Exception as ex:
            row["errors"]+=1;row["last_error"]=str(ex)[:180]
            if any(k in str(ex) for k in ("HTTP 401","HTTP 403","HTTP 429")):break
    return hist,sorted(upcoming,key=lambda e:e["start"]),stats,news,queried,[*events.values(),*extra]
def match_news(e,news):
    names=[str(e[s]).lower().strip() for s in ("home","away")]
    out=[]
    for n in news.get(family(e["league"]),[]):
        if any(len(s)>3 and s in n["headline"].lower() for s in names):out.append(n)
    return out[:5]

OPEN_LEAGUES=[("football","ol:bl1","Bundesliga"),("football","ol:bl2","2. Bundesliga"),("football","ol:bl3","3. Liga")]
def fetch_openliga(league,today):
    sport,code,label=league
    season=today.year if today.month>=7 else today.year-1
    url=f"https://api.openligadb.de/getmatchdata/{code.split(':')[1]}/{season}"
    data=request(url)
    if not isinstance(data,list):raise RuntimeError("Unexpected OpenLigaDB response")
    out=[]
    for m in data:
        try:
            home=m["team1"];away=m["team2"]
            start=m["matchDateTimeUTC"]
            if not start.endswith("Z") and "+" not in start[10:]:start+="Z"
            start=iso_date(start)
            finished=m.get("matchIsFinished") is True
            results=[x for x in m.get("matchResults",[]) if x.get("resultTypeID")==2]
            if finished:
                if len(results)!=1:continue
                h=parse_score(results[0].get("pointsTeam1"));a=parse_score(results[0].get("pointsTeam2"))
                if h is None or a is None:continue
            else:h=a=None
            out.append({"id":str(m["matchID"]),"sport":sport,"league":code,"league_name":label,"start":start,"status":"final" if finished else "scheduled",
                        "home_id":str(home["teamId"]),"away_id":str(away["teamId"]),"home":home["teamName"],"away":away["teamName"],
                        "home_score":h,"away_score":a,"source":"OpenLigaDB (ODbL 1.0)","source_url":f"https://api.openligadb.de/getmatchdata/{m['matchID']}","quote":None})
        except (TypeError,KeyError,ValueError):continue
    return out


OPENFOOTBALL=[
 ("eng.1","of:en.1","Premier League","Europe/London"),
 ("eng.2","of:en.2","Championship","Europe/London"),
 ("esp.1","of:es.1","La Liga","Europe/Madrid"),
 ("ita.1","of:it.1","Serie A","Europe/Rome"),
 ("fra.1","of:fr.1","Ligue 1","Europe/Paris"),
 ("ned.1","of:nl.1","Eredivisie","Europe/Amsterdam"),
 ("por.1","of:pt.1","Primeira Liga","Europe/Lisbon"),
]
def fetch_openfootball(code,label,zone,today):
    import hashlib
    start_year=today.year if today.month>=7 else today.year-1
    season=f"{start_year}-{str(start_year+1)[-2:]}"
    url=f"https://raw.githubusercontent.com/openfootball/football.json/master/{season}/{code.split(':')[1]}.json"
    data=request(url)
    if not isinstance(data.get("matches"),list):raise RuntimeError("Unexpected openfootball data")
    out=[]
    for m in data["matches"]:
        try:
            h,a=m["team1"],m["team2"]
            ft=(m.get("score") or {}).get("ft")
            final=isinstance(ft,list) and len(ft)==2 and all(isinstance(v,int) and v>=0 for v in ft)
            # Do not publish a scheduled kickoff without an explicit time.
            if not m.get("time"):continue
            local=dt.datetime.fromisoformat(m["date"]+"T"+m["time"]).replace(tzinfo=ZoneInfo(zone))
            start=local.astimezone(UTC).isoformat(timespec="seconds")
            identity=hashlib.sha256((season+"|"+h+"|"+a).encode()).hexdigest()[:20]
            out.append({"id":identity,"sport":"football","league":code,"league_name":label,"start":start,"status":"final" if final else "scheduled",
                        "home_id":h,"away_id":a,"home":h,"away":a,"home_score":ft[0] if final else None,"away_score":ft[1] if final else None,
                        "source":"openfootball public-domain schedule","source_url":f"https://github.com/openfootball/football.json/blob/master/{season}/{code.split(':')[1]}.json","quote":None})
        except (ValueError,TypeError,KeyError):continue
    return out
def fetch_nba(today,bootstrap):
    url="https://cdn.nba.com/static/json/staticData/scheduleLeagueV2_1.json"
    d=request(url); dates=d["leagueSchedule"]["gameDates"];out=[]
    for day in dates:
        for m in day.get("games",[]):
            try:
                status=m["gameStatus"]; gid=m["gameId"]
                if status not in (1,3) or not str(gid).startswith(("002","004","006")):continue
                h,a=m["homeTeam"],m["awayTeam"]
                if not h.get("teamId") or not a.get("teamId"):continue
                start=iso_date(m["gameDateTimeUTC"])
                hs,as_=parse_score(h.get("score")),parse_score(a.get("score"))
                if status==3 and (hs is None or as_ is None or hs==as_):continue
                out.append({"id":str(gid),"sport":"basketball","league":"nba:league","league_name":"NBA","start":start,"status":"final" if status==3 else "scheduled",
                        "home_id":str(h["teamId"]),"away_id":str(a["teamId"]),"home":h["teamCity"]+" "+h["teamName"],"away":a["teamCity"]+" "+a["teamName"],
                        "home_score":hs if status==3 else None,"away_score":as_ if status==3 else None,"source":"NBA public league schedule","source_url":url,"quote":None,"neutral":m.get("isNeutral") is True})
            except (TypeError,KeyError,ValueError):continue
    return out
def fetch_nhl(today,bootstrap):
    start=today-dt.timedelta(days=84 if bootstrap else 7);out=[]
    while start<=today:
        url=f"https://api-web.nhle.com/v1/schedule/{start.isoformat()}"
        d=request(url)
        for day in d["gameWeek"]:
            for m in day.get("games",[]):
                try:
                    state=m["gameState"]
                    if state not in ("OFF","FINAL","FUT","PRE") or m.get("gameType") not in (2,3) or m.get("gameScheduleState","OK")!="OK":continue
                    final=state in ("OFF","FINAL");h,a=m["homeTeam"],m["awayTeam"]
                    hs,as_=parse_score(h.get("score")),parse_score(a.get("score"))
                    if final and (hs is None or as_ is None or hs==as_):continue
                    hm=h.get("placeName",{}).get("default",h.get("abbrev",""))+" "+h.get("commonName",{}).get("default","")
                    am=a.get("placeName",{}).get("default",a.get("abbrev",""))+" "+a.get("commonName",{}).get("default","")
                    out.append({"id":str(m["id"]),"sport":"hockey","league":"nhl:league","league_name":"NHL","start":iso_date(m["startTimeUTC"]),"status":"final" if final else "scheduled",
                               "home_id":str(h["id"]),"away_id":str(a["id"]),"home":hm.strip(),"away":am.strip(),"home_score":hs if final else None,"away_score":as_ if final else None,"source":"NHL public league schedule","source_url":url,"quote":None})
                except (TypeError,KeyError,ValueError):continue
        start+=dt.timedelta(days=7)
    return out


def recover_finals(ledger,history,now,limit=24):
    """Bounded direct event lookup for missed finals, never guess or match by name."""
    known={event_key(e) for e in history if valid(e)}
    leagues={l[2]:l for l in LEAGUES}; jobs=[]; at=moment(now)
    for r in ledger.values():
        if r.get("settled") or r.get("inactive") or r.get("superseded_by") or r.get("fixture_key",event_key(r)) in known or r["league"] not in leagues:continue
        age=at-moment(r["start"])
        if dt.timedelta(hours=3)<=age<=dt.timedelta(days=7):jobs.append(r)
    def fetch(r):
        l=leagues[r["league"]]
        if not str(r["id"]).isdigit():return None
        data=request(f"{BASE}/{l[1]}/{l[2]}/summary?event={r['id']}")
        e=parse_event(data.get("header",{}),l)
        if e and valid(e) and event_key(e)==event_key(r) and (e["home_id"],e["away_id"])==(str(r["home_id"]),str(r["away_id"])) and abs((moment(e["start"])-moment(r["start"])).total_seconds())<=21600:return e
    out=[]
    with cf.ThreadPoolExecutor(max_workers=3) as pool:
        for f in cf.as_completed([pool.submit(fetch,r) for r in sorted(jobs,key=lambda r:r["start"],reverse=True)[:limit]]):
            try:
                e=f.result()
                if e:out.append(e)
            except Exception:continue
    return out
