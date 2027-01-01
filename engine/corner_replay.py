"""Daily reconstruction of the current corner-mega research policy."""
from collections import defaultdict
import datetime as dt
import hashlib
from . import expanded, corner_tickets, archive, evidence
from .feed import TZ
from .identity import moment

def evaluate(cache):
    # Restrict to actual paired corner statistics. No player or goal proxies.
    rows=[];seen=set()
    for entry in cache.values():
        r=entry.get("data") or {};pair=r.get("stats",{}).get("corners")
        if not isinstance(pair,(list,tuple)) or len(pair)!=2 or not all(type(x) is int and x>=0 for x in pair):continue
        key=(r["league"],r["id"])
        if key in seen:continue
        seen.add(key)
        rows.append({**r,"stats":{"corners":pair}})
    rows.sort(key=lambda r:r["start"]);days=defaultdict(list)
    for r in rows:days[moment(r["start"]).astimezone(TZ).date().isoformat()].append(r)
    tracked=[];no_ticket=0;qualified_days=0;forecasts=0;records=[];ledger={};actuals={}
    for day,events in sorted(days.items()):
        now=dt.datetime.fromisoformat(day).replace(tzinfo=TZ).isoformat();cutoff=moment(now)-dt.timedelta(hours=6)
        bins=defaultdict(list)
        for start,k,p,y in tracked:
            if moment(start)<=cutoff:bins[k].append(("yes",p,y))
        prior={k:{"confidence_bins":evidence.summarize(v)} for k,v in bins.items()}
        candidates=[]
        for r in events:
            if moment(r["start"])<=moment(now):continue
            ms=[m for m in expanded.stat_predictions(r,rows,now) if m["id"] in expanded.CORNER_COMBOS]
            if not ms:continue
            forecasts+=1;k=r["league"]+":"+r["id"]
            e={"key":k,"id":r["id"],"sport":"football","league":r["league"],"league_name":r["league"],
               "home":"espn:"+r["home_id"],"away":"espn:"+r["away_id"],"start":r["start"],
               "expanded_markets":[{**m,"forecast_at":now} for m in ms]}
            candidates.append(e)
            for m in ms:
                p=next(x["p"] for x in m["outcomes"] if x["id"]=="yes")
                y=bool(expanded.CORNER_COMBOS[m["id"]][1](*r["stats"]["corners"]))
                tracked.append((r["start"],m["id"],p,y));actuals[k,m["id"]]=y
        if candidates:qualified_days+=1
        card=corner_tickets.select(candidates,day,ledger,{r["key"] for r in candidates},now,prior)[0]
        if not card.get("legs"):no_ticket+=1;continue
        won=all(actuals[l["event_key"],l["market_id"]] for l in card["legs"])
        records.append({"date":day,"legs":len(card["legs"]),"p":card["joint_estimate"],"won":won})
    n=len(records)
    return {"policy":corner_tickets.VERSION,"scope":"Retrospective midnight Brussels stat-only reconstruction using earlier completed matches and earlier forecast evidence, six-hour assumed result lag. No original fixture-list, news or price snapshots. Cached matches are incomplete; not ROI or prospective performance.",
            "source_corner_matches":len(rows),"days":len(days),"forecastable_matches":forecasts,"forecastable_days":qualified_days,"days_without_ticket":no_ticket,"tickets":n,"wins":sum(r["won"] for r in records),"observed":sum(r["won"] for r in records)/n if n else None,"mean_estimate":sum(r["p"] for r in records)/n if n else None,"records":records}

def main():
    from pathlib import Path
    root=Path(__file__).resolve().parents[1];p=root/"state"/"expanded-stat-cache.json.gz"
    if not p.exists():return
    result=evaluate(archive.read(p,{}));result["input_sha256"]=hashlib.sha256(p.read_bytes()).hexdigest()
    archive.write(root/"site"/"data"/"corner-policy-replay.json",result)
    print("Corner replay:",result["source_corner_matches"],"matches;",result["tickets"],"reconstructed tickets")
if __name__=="__main__":main()
