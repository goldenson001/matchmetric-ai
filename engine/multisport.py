"""Permitted historical score research. No raw odds/player feeds, no live settlement."""
import argparse,csv,datetime as dt,hashlib,io,json,urllib.request,urllib.error,zipfile
from pathlib import Path
from collections import defaultdict
from . import archive,historical as H
ROOT=H.ROOT; STATE=ROOT/"state"/"research"/"other"
NBA_REF="4c1ff5e3aef1816ae04af63218015066e186c147"
SOURCES={
 "nba":("https://raw.githubusercontent.com/fivethirtyeight/data/"+NBA_REF+"/nba-elo/nbaallelo.csv","FiveThirtyEight; game information from Basketball-Reference.com","CC BY 4.0","basketball"),
 "nfl":("https://github.com/nflverse/nflverse-data/releases/download/schedules/games.csv","nflverse; schedules maintained by Lee Sharpe","CC BY 4.0","american-football"),
 "mlb":("https://www.retrosheet.org/gamelogs/","Retrosheet","Retrosheet data-use notice","baseball")}
NOTICE="The information used here was obtained free of charge from and is copyrighted by Retrosheet. Interested parties may contact Retrosheet at 20 Sunset Rd., Newark, DE 19711."
def fetch(url,limit=25_000_000):
    req=urllib.request.Request(url,headers={"User-Agent":"MatchMetricAI research (bounded historical download)"})
    with urllib.request.urlopen(req,timeout=25) as response:
        raw=response.read(limit+1)
        if len(raw)>limit:raise ValueError("response exceeds bound")
        return raw
def integer(x):
    v=float(x)
    if not v.is_integer() or not 0<=v<=300:raise ValueError("invalid score")
    return int(v)
def row(id,date,home,away,hs,as_,neutral=False):
    d=dt.date.fromisoformat(date)
    if not id or not home or not away or home==away or not 1999<=d.year<=2026:raise ValueError("invalid fixture")
    return {"id":id,"match_date":date,"home":home,"away":away,"home_score":integer(hs),"away_score":integer(as_),"neutral":neutral}
def parse_nba(raw):
    groups=defaultdict(list)
    for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        try:
            if r["lg_id"]!="NBA" or r["game_location"]!="H" or r["is_playoffs"]!="0":continue
            y=int(r["year_id"])
            if not 2000<=y<=2026:continue
            d=dt.datetime.strptime(r["date_game"],"%m/%d/%Y").date().isoformat()
            x=row(r["game_id"],d,r["team_id"],r["opp_id"],r["pts"],r["opp_pts"])
            if x["home_score"]!=x["away_score"]:groups[str(y)].append(x)
        except (ValueError,TypeError,KeyError):continue
    return groups
def parse_nfl(raw):
    groups=defaultdict(list)
    for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))):
        try:
            y=int(r["season"])
            if not 1999<=y<=2025 or r["game_type"]!="REG":continue
            x=row(r["game_id"],r["gameday"],r["home_team"],r["away_team"],r["home_score"],r["away_score"],r.get("location")=="Neutral")
            groups[str(y)].append(x)
        except (ValueError,TypeError,KeyError):continue
    return groups
def parse_mlb(raw,year):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        a=[i for i in z.infolist() if i.filename.upper().endswith("GL"+str(year)+".TXT") and i.file_size<=15_000_000]
        if len(a)!=1:raise ValueError("unrecognized game log archive")
        records=csv.reader(io.StringIO(z.read(a[0]).decode("latin-1")))
        out=[]
        for r in records:
            try:
                # Exclude games completed later, forfeits, protests upheld and ties.
                if r[13] or r[14] or "X" in r[15] or "Y" in r[15]:continue
                date=dt.datetime.strptime(r[0],"%Y%m%d").date()
                if date.year!=year:continue
                x=row(r[0]+":"+r[1]+":"+r[6]+":"+r[3],date.isoformat(),r[6],r[3],r[10],r[9])
                if x["home_score"]!=x["away_score"]:out.append(x)
            except (ValueError,TypeError,IndexError):continue
    return {str(year):out}
def clean(rows):
    by={};conflicts=set()
    for r in rows:
        k=r["id"]
        if k in by and by[k]!=r:conflicts.add(k)
        else:by[k]=r
    return sorted((r for k,r in by.items() if k not in conflicts),key=lambda r:(r["match_date"],r["id"])),len(conflicts)
def save(league,raw,groups,url):
    _,source,license,sport=SOURCES[league];count=0
    for season,rows in groups.items():
        rows,conflicts=clean(rows)
        if len(rows)<100:continue
        p=STATE/league/(season+".json.gz")
        if p.exists():continue
        archive.write(p,{"schema":1,"league":league,"sport":sport,"season":season,"source":source,"license":license,"source_url":url,"source_sha256":hashlib.sha256(raw).hexdigest(),"conflicts":conflicts,"matches":rows},True);count+=1
    return count
def run(limit=4):
    STATE.mkdir(parents=True,exist_ok=True)
    state=archive.read(STATE/"status.json.gz",{});attempts=0;added=0
    # NHL and NCAA require a separately verified dataset. Do not scrape restricted sources.
    jobs=[("nfl",None),("nba",None)]+[("mlb",y) for y in (2025,2024,2023,2026,*range(2022,2010,-1))]
    for league,y in jobs:
        key=league+":"+str(y)
        if state.get(key,{}).get("status") in ("complete","unavailable"):continue
        if attempts>=limit:break
        url=SOURCES[league][0] if y is None else SOURCES[league][0]+f"gl{y}.zip"
        attempts+=1
        try:
            raw=fetch(url); groups=parse_nba(raw) if league=="nba" else parse_nfl(raw) if league=="nfl" else parse_mlb(raw,y)
            n=save(league,raw,groups,url)
            if not n and not (any((STATE/league/(str(v)+".json.gz")).is_file() for v in groups) if y is None else (STATE/league/(str(y)+".json.gz")).is_file()):raise ValueError("no valid season")
            added+=n;state[key]={"status":"complete","shards":n}
        except urllib.error.HTTPError as ex:state[key]={"status":"unavailable" if ex.code==404 else "retry","error":"HTTP "+str(ex.code)}
        except (OSError,ValueError,KeyError,TypeError,zipfile.BadZipFile) as ex:state[key]={"status":"retry","error":type(ex).__name__}
    archive.write(STATE/"status.json.gz",state,True)
    result={}
    for l,(_,source,license,sport) in SOURCES.items():
        shards=[archive.read(p,{}) for p in (STATE/l).glob("*.json.gz")]
        result[l]={"source":source,"license":license,"sport":sport,"matches":sum(len(s["matches"]) for s in shards),"seasons":sorted(s["season"] for s in shards),"first_date":min((r["match_date"] for s in shards for r in s["matches"]),default=None),"last_date":max((r["match_date"] for s in shards for r in s["matches"]),default=None)}
    report={"schema":1,"sources":result,"matches":sum(x["matches"] for x in result.values()),"new_shards":added,"requests_attempted":attempts,"status":state,"retrosheet_notice":NOTICE}
    archive.write(ROOT/"site"/"data"/"multisport.json",report);print(json.dumps(report))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--limit",type=int,default=4);run(max(0,min(p.parse_args().limit,8)))
