"""Prospective availability observations; no retrospective lineup leakage."""
import datetime as dt, json, urllib.parse
from .feed import BASE,request,now_iso,LEAGUES
from .identity import moment
from .model import event_key
from collections import Counter
SOCCER={l[2] for l in LEAGUES if l[0]=="football"}
def parse_lineup(fixture,data,observed):
    try:
        comp=data["header"]["competitions"][0]
        if str(comp["id"])!=fixture["id"] or moment(comp["date"])!=moment(fixture["start"]):return None
        if comp["status"]["type"]["state"]!="pre" or not moment(observed)<moment(fixture["start"]):return None
        teams={x["homeAway"]:str(x["team"]["id"]) for x in comp["competitors"]}
        if teams!={"home":fixture["home_id"],"away":fixture["away_id"]}:return None
        counts={};starters={}
        for r in data.get("rosters",[]):
            side=r["homeAway"]
            if side not in teams or str(r["team"]["id"])!=teams[side] or side in counts:return None
            ids=[str(x["athlete"]["id"]) for x in r.get("roster",[]) if x.get("starter") is True]
            if len(ids)!=len(set(ids)) or len(ids)>11:return None
            counts[side]=len(ids)
            starters[side]=[{"id":str(x["athlete"]["id"]),"name":str(x["athlete"].get("displayName") or x["athlete"].get("fullName") or "")[:120]} for x in r.get("roster",[]) if x.get("starter") is True and (x["athlete"].get("displayName") or x["athlete"].get("fullName"))]
        if set(counts)!={"home","away"}:return None
        return {"source":"ESPN public match summary (unofficial interface)","observed_at":observed,"fixture_key":event_key(fixture),"kickoff":fixture["start"],"starter_counts":counts,"starters":starters,"status":"reported_starting_elevens" if all(x==11 for x in counts.values()) else "not_complete",
                "note":"Provider-marked starters observed before kickoff; not a guarantee of official final team sheets. Zero reports do not mean zero injuries."}
    except (ValueError,TypeError,KeyError,IndexError,AttributeError):return None
def collect(fixtures,clock=now_iso,reader=request):
    now=moment(clock());out={};attempts=0
    # Prioritize fixtures close to kick-off; never poll started matches or blocked endpoints.
    for e in sorted(fixtures,key=lambda x:x["start"]):
        if e["league"] not in SOCCER or not dt.timedelta(0)<moment(e["start"])-now<=dt.timedelta(hours=3):continue
        if attempts>=16:break
        attempts+=1
        try:
            url=f"{BASE}/soccer/{e['league']}/summary?"+urllib.parse.urlencode({"event":e["id"]})
            r=parse_lineup(e,reader(url),clock())
            if r:out[event_key(e)]=r
        except Exception as exc:
            if any(f"HTTP {x}" in str(exc) for x in (401,403,429)):break
    return out,{"attempts":attempts,"observed":len(out),"complete":sum(v["status"]=="reported_starting_elevens" for v in out.values())}
def attach(row,observation):
    if not observation:return
    try:
        if observation["fixture_key"]!=row.get("fixture_key",row.get("key")) or moment(observation["kickoff"])!=moment(row["start"]) or moment(observation["observed_at"])>=moment(row["start"]):return
        history=row.setdefault("availability_observations",[])
        # Repeated identical status is not a new independent observation.
        sig=(observation["source"],observation.get("starter_counts"),observation.get("team_report_counts"))
        if not any((o["source"],o.get("starter_counts"),o.get("team_report_counts"))==sig for o in history):history.append(observation)
    except (ValueError,KeyError,TypeError):return
def nfl_observation(fixture,report,now):
    if fixture.get("league")!="nfl" or moment(now)>=moment(fixture["start"]):return None
    # Only use a timestamped exact ESPN game ID and kickoff. No team-name guessing.
    matches=[]
    for season in report.get("seasons",{}).values():
        observed=season.get("observed_at")
        try:
            if not dt.timedelta(0)<=moment(now)-moment(observed)<=dt.timedelta(hours=24):continue
            for r in season.get("upcoming_team_reports",[]):
                if str(r.get("espn_id"))==fixture["id"] and moment(r["kickoff"])==moment(fixture["start"]):
                    matches.append((r,observed))
        except (ValueError,TypeError,KeyError):continue
    if not matches:return None
    return {"source":"nflverse injury report (observed team counts)","fixture_key":event_key(fixture),"kickoff":fixture["start"],
            "observed_at":max(t for _,t in matches),"team_report_counts":{r["team"]:r["status_counts"] for r,_ in matches},"status":"reported_counts",
            "note":"Reported absences/questionable statuses, not a medical assessment or complete roster. No probability adjustment until validated."}
