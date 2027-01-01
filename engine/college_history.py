"""Bounded SportsDataverse scores-only fallback using exact ESPN IDs."""
import datetime as dt, hashlib, io, urllib.request
from collections import Counter
from .identity import moment
from .model import event_key, valid
from .archive import read, write
from .feed import now_iso
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CACHE=ROOT/"state"/"college-history"
PUBLIC=ROOT/"site"/"data"/"college-history.json"
BASE="https://github.com/sportsdataverse/sportsdataverse-data/releases/download/"
SOURCE="https://github.com/sportsdataverse/sportsdataverse-data"
SOURCES={"mens-college-basketball":("espn_mens_college_basketball_schedules","mbb","NCAA Men's Basketball"),
         "womens-college-basketball":("espn_womens_college_basketball_schedules","wbb","NCAA Women's Basketball")}
COLS=["game_id","date","home_id","away_id","home_display_name","away_display_name","home_score","away_score","status_type_completed","status_type_name","status_type_state","neutral_site","time_valid","season"]
LICENSE="SportsDataverse compilation CC BY 4.0; upstream rights remain with their holders"
def season_for(now):
    d=moment(now)
    return d.year+int(d.month>=7)
def source_url(league,season):
    tag,prefix,_=SOURCES[league]
    return f"{BASE}{tag}/{prefix}_schedule_{season}.parquet"
def decode(raw):
    import pyarrow.parquet as pq
    t=pq.read_table(io.BytesIO(raw),columns=COLS)
    if t.num_rows>15_000:raise ValueError("row limit")
    return t.to_pylist()
def parse(rows,league,season,now):
    parsed={};bad=0;conflicts=set();cutoff=moment(now)-dt.timedelta(hours=6)
    for x in rows:
        try:
            if x["status_type_completed"] is not True or x["status_type_state"]!="post" or x["status_type_name"]!="STATUS_FINAL" or x["time_valid"] is not True:continue
            if int(x["season"])!=season:raise ValueError()
            kickoff=moment(x["date"]);h,a=x["home_score"],x["away_score"]
            ids=[str(x[k]) for k in ("game_id","home_id","away_id")]
            if kickoff>cutoff or not all(i.isdigit() and int(i)>0 for i in ids) or type(h) is not int or type(a) is not int or not (0<=h<=250 and 0<=a<=250) or h==a:raise ValueError()
            home,away=x["home_display_name"],x["away_display_name"]
            if not isinstance(home,str) or not home.strip() or not isinstance(away,str) or not away.strip() or ids[1]==ids[2]:raise ValueError()
            e={"id":ids[0],"league":league,"league_name":SOURCES[league][2],"sport":"basketball","start":kickoff.isoformat(timespec="seconds"),
               "home":home,"away":away,"home_id":ids[1],"away_id":ids[2],"home_score":h,"away_score":a,"status":"final","neutral":x["neutral_site"] is True,
               "source":"SportsDataverse compiled ESPN scores (CC BY 4.0 compilation)","source_url":f"https://www.espn.com/{'mens' if league.startswith('mens') else 'womens'}-college-basketball/game/_/gameId/{ids[0]}","quote":None}
            if ids[0] in parsed and parsed[ids[0]]!=e:conflicts.add(ids[0])
            parsed[ids[0]]=e
        except (KeyError,ValueError,TypeError):bad+=1
    return [e for k,e in parsed.items() if k not in conflicts],{"input_rows":len(rows),"invalid":bad,"conflicts":len(conflicts)}
def collect(league,season,now,raw=None):
    url=source_url(league,season)
    if raw is None:
        with urllib.request.urlopen(url,timeout=30) as r:raw=r.read(8_000_001)
    if len(raw)>8_000_000:raise ValueError("download limit")
    rows,meta=parse(decode(raw),league,season,now)
    if len(rows)<100:raise ValueError("insufficient valid completed games")
    return {**meta,"source_url":url,"sha256":hashlib.sha256(raw).hexdigest(),"observed_at":now,"season":season,"rows":rows}
def lookup(now):
    season=season_for(now);rows=[]
    for league in SOURCES:
        record=read(CACHE/(league+f"-{season}.json.gz"),{})
        if not record:continue
        # Old snapshot cannot establish a current fixture but its historical finals
        # remain usable. Never create upcoming fixtures from this archive.
        rows.extend(record.get("rows",[]))
    return rows
def display_lookup(now):
    """Previous-season completed scores used only for visible history."""
    season=season_for(now)-1;rows=[]
    for league in SOURCES:
        record=read(CACHE/(league+f"-{season}.json.gz"),{})
        rows.extend(record.get("rows",[]))
    return rows

def merge(primary,imported):
    existing={event_key(e):e for e in primary};conflicts=set();added=0;matched=0
    def fact(e):return (e["home_id"],e["away_id"],moment(e["start"]),e["home_score"],e["away_score"])
    for e in imported:
        k=event_key(e)
        if k in existing:
            a,b=fact(existing[k]),fact(e)
            # Exact event ID, team IDs and scores with a short kickoff revision
            # are corroboration, not a conflicting score. Prefer the live source.
            if a[:2]!=b[:2] or a[3:]!=b[3:] or abs((a[2]-b[2]).total_seconds())>21600:conflicts.add(k)
            else:matched+=1
        else:existing[k]=e;added+=1
    return [e for k,e in existing.items() if k not in conflicts],{"added":added,"matched":matched,"conflicting_event_ids":len(conflicts)}
def main():
    now=now_iso();year=season_for(now);report={"source":SOURCE,"license":LICENSE,"scope":"Final scores only, exact ESPN event and team IDs. No odds or raw feed redistribution. Source is a compiled scoreboard, not an independent official source. Older games augment model context and exact-ID settlement; today's fixtures remain from the live feed.","leagues":{}}
    for l in SOURCES:
        path=CACHE/(l+f"-{year}.json.gz");old=read(path,{})
        attempt="cached"
        if old.get("observed_at","")[:10]!=now[:10]:
            try:
                old=collect(l,year,now);write(path,old,True);attempt="verified"
            except Exception as exc:attempt="stale" if old else "unavailable"
        report["leagues"][l]={**{k:v for k,v in old.items() if k!="rows"},"completed_matches":len(old.get("rows",[])),"status":attempt}
    report["previous_season_display_only"]={}
    for l in SOURCES:
        past=year-1;path=CACHE/(l+f"-{past}.json.gz");old=read(path,{})
        attempt="cached"
        if not old or len(old.get("rows",[]))<100:
            try:old=collect(l,past,now);write(path,old,True);attempt="verified"
            except Exception:attempt="unavailable"
        report["previous_season_display_only"][l]={**{k:v for k,v in old.items() if k!="rows"},"completed_matches":len(old.get("rows",[])),"status":attempt}
    write(PUBLIC,report);print(report)
if __name__=="__main__":main()
