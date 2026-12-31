"""Non-pruning, day-sharded durable forecast/ticket records and public archive."""
from collections import defaultdict
from pathlib import Path
import datetime as dt, json, gzip

def read(path,default):
    if not path.exists():return default
    with gzip.open(path,"rt",encoding="utf-8") as f:return json.load(f)
def encode(data):return json.dumps(data,ensure_ascii=False,separators=(",",":"),sort_keys=True).encode()
def write(path,data,compressed=False):
    path.parent.mkdir(parents=True,exist_ok=True)
    raw=encode(data)
    if compressed:raw=gzip.compress(raw,mtime=0)
    if path.exists() and path.read_bytes()==raw:return
    tmp=path.with_suffix(".tmp");tmp.write_bytes(raw);tmp.replace(path)
def load(state):
    # Legacy seed is never deleted. Shards, including the updated result, take precedence.
    matches=read(state/"ledger.json.gz",{});tickets=read(state/"parlays.json.gz",{})
    for path in sorted((state/"archive").glob("*.json.gz")):
        data=read(path,{})
        matches.update(data["matches"]);tickets.update(data["parlays"])
    return matches,tickets
def day_of(row):
    from .feed import TZ
    return dt.datetime.fromisoformat(row["start"]).astimezone(TZ).date().isoformat()
def status(row):
    if row.get("settled"):return "settled"
    if row.get("inactive"):return "void"
    return "pending"
def publish(state,public,matches,tickets):
    days=defaultdict(lambda:{"matches":{},"parlays":{}})
    for k,r in matches.items():days[day_of(r)]["matches"][k]=r
    for k,r in tickets.items():days[r.get("date",k[:10])]["parlays"][k]=r
    index=[]
    for day,records in sorted(days.items(),reverse=True):
        # State sharded per day so long-term files stay bounded.
        write(state/"archive"/(day+".json.gz"),records,True)
        rows=sorted(records["matches"].values(),key=lambda x:x["start"])
        parlays=list(records["parlays"].values())
        # Preserve locked probabilities, all outcomes, observations and evidence.
        payload={"schema":1,"date":day,"matches":rows,"parlays":parlays}
        write(public/"archive"/(day+".json.gz"),payload,True)
        index.append({"date":day,"matches":len(rows),"settled":sum(status(r)=="settled" for r in rows),
                      "void":sum(status(r)=="void" for r in rows),"parlays":len(parlays),
                      "builders":sum(bool(r.get("builder")) for r in rows),
                      "tickets_won":sum(p.get("status")=="won" for p in parlays),
                      "tickets_lost":sum(p.get("status")=="lost" for p in parlays)})
    write(public/"archive"/"index.json",{"schema":1,"days":index,"total_matches":len(matches),"total_parlays":len(tickets)})
    return {"days":len(index),"matches":len(matches),"parlays":len(tickets),
            "published_bytes":sum(p.stat().st_size for p in (public/"archive").glob("*.json*"))}


def record_quote(row,quote):
    """Retain forecast-associated, timestamped Odds API observations, not bulk feed data.
    Source permits retention and analytical application use; do not archive raw API responses.
    """
    from .identity import moment
    if not quote or not str(quote.get("provider","")).endswith(" via The Odds API"):return
    try:
        seen=moment(quote["observed_at"]);retrieved=moment(quote["retrieved_at"])
        if not seen<=retrieved<moment(row["start"]) or retrieved-seen>dt.timedelta(hours=2):return
        if not quote.get("prices"):return
        entry={k:quote[k] for k in ("provider","market","prices","observed_at","retrieved_at")}
        observations=row.setdefault("quote_observations",[])
        # Repeated retrieval of identical source update does not add a new observation.
        if not any((o["provider"],o["market"],o["observed_at"],o["prices"])==(entry["provider"],entry["market"],entry["observed_at"],entry["prices"]) for o in observations):
            observations.append(entry)
    except (KeyError,ValueError,TypeError):return

def quoted_market_performance(rows):
    """Compare frozen forecasts with one actual pre-start quote per market/event.
    Quotes may arrive later than the forecast; this is not a same-time comparison.
    No combination odds and no actual wager/ROI claims.
    """
    from .identity import moment
    scores=defaultdict(list)
    for row in rows:
        if not row.get("settled") or row.get("superseded_by"):continue
        for m in row.get("markets",[]):
            y=m.get("actual");p={o["id"]:o["p"] for o in m["outcomes"]}
            if y not in p:continue
            candidates=[]
            for q in row.get("quote_observations",[]):
                try:
                    if q["market"]!=m["id"] or set(q["prices"])!=set(p):continue
                    if not moment(q["observed_at"])<=moment(q["retrieved_at"])<moment(row["start"]):continue
                    inv={k:1/v["decimal"] for k,v in q["prices"].items()}
                    if not all(0<x<1 for x in inv.values()):continue
                    candidates.append((moment(q["retrieved_at"]),q["provider"],inv))
                except (KeyError,ValueError,TypeError,ZeroDivisionError):continue
            if not candidates:continue
            _,_,inv=min(candidates,key=lambda x:(x[0],x[1]));mass=sum(inv.values());base={k:v/mass for k,v in inv.items()}
            loss=lambda r:sum((v-int(k==y))**2 for k,v in r.items())/len(r)
            scores[row["sport"]+":"+m["id"]].append((loss(p),loss(base),int(max(p,key=p.get)==y),int(max(base,key=base.get)==y)))
    return {k:{"n":len(s),**{key:sum(x[i] for x in s)/len(s) for i,key in enumerate(("model_brier","market_brier","model_accuracy","market_accuracy"))}} for k,s in scores.items()}
