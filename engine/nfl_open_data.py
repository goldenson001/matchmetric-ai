"""nflverse licensed injury-report coverage; timestamp-aware research only."""
import csv, datetime as dt, hashlib, io, urllib.request
from collections import defaultdict, Counter
from zoneinfo import ZoneInfo
from .identity import moment
from .run import PUBLIC, STATE, read_json, write_json
from .archive import write
from .feed import now_iso

BASE="https://github.com/nflverse/nflverse-data/releases/download/"
SOURCE="https://github.com/nflverse/nflverse-data"
LIMIT=8_000_000

def download(path):
    with urllib.request.urlopen(BASE+path,timeout=30) as r:raw=r.read(LIMIT+1)
    if len(raw)>LIMIT:raise ValueError("size limit")
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))),hashlib.sha256(raw).hexdigest()

def analyze(rows,games,season,observed_at):
    # NFL schedule clock is Eastern; only explicit, unambiguous regular-season games.
    schedule={}
    for g in games:
        if g.get("season")!=str(season) or g.get("game_type")!="REG":continue
        try:
            kickoff=dt.datetime.fromisoformat(g["gameday"]+"T"+g["gametime"]).replace(tzinfo=ZoneInfo("America/New_York"))
            for side in ("home","away"):
                key=(g["week"],g[side+"_team"])
                if key in schedule:raise ValueError("duplicate team/week")
                schedule[key]=(g["game_id"],kickoff,g.get("espn"))
        except (KeyError,ValueError,TypeError):continue
    report=Counter();timed=defaultdict(dict);current=defaultdict(dict)
    for r in rows:
        try:
            if r["season"]!=str(season) or r["game_type"]!="REG":continue
            key=(r["week"],r["team"]);player=r["gsis_id"]
            if not player or key not in schedule:continue
            _,kickoff,_=schedule[key];status=r.get("report_status","").strip().lower()
            report["matched_rows"]+=1
            if status not in {"out","doubtful","questionable","probable"}:continue
            report["explicit_status_rows"]+=1
            stamp=r.get("date_modified")
            if stamp:
                seen=moment(stamp)
                if seen>moment(observed_at):continue
                if seen<kickoff:
                    report["timestamped_pre_kickoff_rows"]+=1
                    prev=timed[key].get(player)
                    if prev is None or prev[0]<seen:timed[key][player]=(seen,status)
                    elif prev[0]==seen and prev[1]!=status:timed[key][player]=(seen,"conflict")
            if moment(observed_at)<kickoff:
                prev=current[key].get(player)
                current[key][player]=status if prev is None or prev==status else "conflict"
        except (ValueError,TypeError,KeyError,AttributeError):continue
    # Retain counts, not player names or private medical information. Missing players
    # aren't assumed healthy; zero reports isn't a zero-injury estimate.
    summary=[]
    for key,players in current.items():
        counts=Counter(players.values())
        game_id,kickoff,espn_id=schedule[key]
        summary.append({"game_id":game_id,"espn_id":espn_id,"week":key[0],"team":key[1],"kickoff":kickoff.isoformat(),"status_counts":dict(counts)})
    return {"season":season,"source_rows":len(rows),**dict(report),"timestamped_team_weeks":len(timed),
            "upcoming_team_reports":sorted(summary,key=lambda x:(x["kickoff"],x["team"]))}

def main():
    path=PUBLIC/"nfl-injury-research.json";out=read_json(path,{})
    now=now_iso();year=int(now[:4])-(int(now[5:7])<7)
    if out.get("method")==2 and out.get("status")=="verified" and out.get("observed_at","")[:10]==now[:10]:
        snapshot=STATE/"research"/"nfl-injuries"/(now[:10]+".json.gz")
        if not snapshot.exists():write(snapshot,out,True)
        return
    try:
        games,gh=download("schedules/games.csv");reports={}
        for season in (year-2,year-1,year):
            try:
                rows,h=download(f"injuries/injuries_{season}.csv");observed=now_iso()
                result=analyze(rows,games,season,observed)
                reports[str(season)]={**result,"source_sha256":h,"observed_at":observed,"status":"verified"}
            except Exception as e:reports[str(season)]={"status":"unavailable","error":type(e).__name__}
        status="verified" if any(r["status"]=="verified" for r in reports.values()) else "unavailable"
        out={"method":2,"source":SOURCE,"license":"CC BY 4.0","status":status,"observed_at":now_iso(),"schedule_sha256":gh,"seasons":reports,
             "scope":"Actual report coverage, not an injury probability model. Historical rows without pre-kickoff timestamps are NOT used as past forecast inputs. Upcoming team status counts are snapshots, not complete rosters or verified starting lineups."}
        if status=="verified":
            # immutable daily observed snapshots; no retroactive manufacture.
            snapshot=STATE/"research"/"nfl-injuries"/(now[:10]+".json.gz")
            if not snapshot.exists():write(snapshot,out,True)
    except Exception as e:
        out={"source":SOURCE,"license":"CC BY 4.0","status":"unavailable","observed_at":now_iso(),"error":type(e).__name__}
    write_json(path,out);print("NFL injury source:",out["status"])
if __name__=="__main__":main()
