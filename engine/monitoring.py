"""Public aggregate operational and forecast health telemetry; no secret inputs."""
import datetime as dt
import math
from collections import defaultdict
from .identity import moment
from .feed import TZ
from .model import brier
from . import live_research

def summarize(rows):
    if not rows:return {"n":0}
    return {"n":len(rows),"accuracy":sum(y for _,y,_ in rows)/len(rows),
            "mean_confidence":sum(p for p,_,_ in rows)/len(rows),"brier":sum(b for _,_,b in rows)/len(rows)}

def report(ledger,tickets,dashboard):
    now=moment(dashboard["generated_at"]);date=now.astimezone(TZ).date()
    # Report missing score and missing final statistics separately, never
    # classifying unknown as a loss. Apply a generous six-hour grace period.
    overdue=defaultdict(int);final_stat_pending=defaultdict(int);markets=defaultdict(list)
    quote_scores=defaultdict(list);live=defaultdict(lambda:{"matches":0,"samples":0,"settled_matches":0});stat_matches=set();stat_overdue=set()
    for r in ledger.values():
        if r.get("superseded_by") or (r.get("inactive") and not r.get("settled")):continue
        if r.get("live_observations"):
            l=live[r["sport"]];l["matches"]+=1;l["samples"]+=len(r["live_observations"]);l["settled_matches"]+=bool(r.get("settled"))
        if not r.get("settled"):
            if moment(r["start"])<now-dt.timedelta(hours=6):overdue[r["sport"]]+=1
            continue
        for m in r.get("markets",[])+r.get("expanded_markets",[]):
            y=m.get("actual"); key=r["sport"]+":"+(("player_"+m["player_kind"]) if m.get("player_kind") else m["id"])
            if y is None:
                if m.get("stat_kind") or m.get("player_kind"):
                    final_stat_pending[key]+=1;stat_matches.add(r["key"] if "key" in r else r.get("id","unknown"))
                    if moment(r["start"])<now-dt.timedelta(hours=6):stat_overdue.add(r["key"] if "key" in r else r.get("id","unknown"))
                continue
            v=brier(m,y)
            if v is None:continue
            o=max(m["outcomes"],key=lambda x:x["p"]);markets[key].append((o["p"],int(o["id"]==y),v))
            # Strict same-time comparison: never count prices collected after
            # issuance, even if they precede kickoff.
            p={o["id"]:o["p"] for o in m["outcomes"]};eligible=[]
            for q in r.get("quote_observations",[]):
                try:
                    t=moment(q["retrieved_at"]);seen=moment(q["observed_at"]);issued=moment(r["forecast_at"])
                    if q["market"]!=m["id"] or set(q["prices"])!=set(p):continue
                    if not issued-dt.timedelta(hours=2)<=seen<=t<=issued:continue
                    inv={k:1/float(x["decimal"]) for k,x in q["prices"].items()}
                    if not all(math.isfinite(x) and 0<x<1 for x in inv.values()):continue
                    eligible.append((t,q["provider"],inv))
                except (KeyError,ValueError,TypeError,ZeroDivisionError):continue
            if eligible:
                _,_,inv=max(eligible,key=lambda a:(a[0],a[1]));mass=sum(inv.values())
                base=sum((x/mass-int(k==y))**2 for k,x in inv.items())/len(inv)
                quote_scores[key].append((v,base))
    ticket_stats=defaultdict(lambda:{"issued":0,"won":0,"lost":0,"void":0,"pending":0,"predicted":[]})
    for t in tickets.values():
        key=t.get("kind","standard")+":"+t.get("tier","unknown")
        v=ticket_stats[key];v["issued"]+=1;st=t.get("status","pending")
        if st not in ("won","lost","void","pending"):st="pending"
        v[st]+=1
        if st in ("won","lost"):v["predicted"].append(t["joint_estimate"])
    for v in ticket_stats.values():
        ps=v.pop("predicted");v["settled"]=len(ps)
        v["observed"]=v["won"]/len(ps) if ps else None
        v["mean_estimate"]=sum(ps)/len(ps) if ps else None
    edition=moment(dashboard["edition_generated_at"]).astimezone(TZ)
    target=dt.datetime.combine(date,dt.time(0,30),tzinfo=TZ)
    return {"schema":1,"checked_at":dashboard["generated_at"],
            "publication_delay_minutes":max(0,round((edition-target).total_seconds()/60)) if edition.date()==date else None,
            "edition_current":dashboard.get("date")==date.isoformat(),
            "overdue_scores":dict(overdue),"unsettled_stats":dict(final_stat_pending),"stat_pending_matches":len(stat_matches),"stat_overdue_matches":len(stat_overdue),"live_research":dict(live),"halftime_shadow":live_research.evaluate(ledger),
            "market_metrics":{k:summarize(v) for k,v in sorted(markets.items())},
            "same_time_prices":{k:{"n":len(v),"model_brier":sum(x[0] for x in v)/len(v),"market_brier":sum(x[1] for x in v)/len(v)} for k,v in quote_scores.items()},
            "tickets":dict(ticket_stats)}
