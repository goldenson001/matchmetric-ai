"""Daily publication lock: result observations are separate from forecasts."""
from .identity import family, same_fixture, moment

def locked(previous, day):
    return previous.get("date")==day and previous.get("status")!="initializing" and isinstance(previous.get("matches"),list) and bool(previous.get("generated_at")) and (previous.get("status")!="source_unavailable" or bool(previous.get("matches")))

def observe(ledger, observations, now):
    by_id={}
    for e in observations:
        if e.get("status") in ("scheduled","live","final","inactive"):
            by_id.setdefault((e["league"],str(e["id"])),[]).append(e)
    for r in ledger.values():
        if r.get("settled") or r.get("inactive"):continue
        # Exact identity and kickoff; provider aliases may use different IDs.
        direct=[e for e in by_id.get((r["league"],str(r["id"])),[]) if
                str(e["home_id"])==str(r["home_id"]) and str(e["away_id"])==str(r["away_id"]) and moment(e["start"])==moment(r["start"])]
        if not direct and (moment(now)-moment(r["start"])).total_seconds()>172800:continue
        matches=direct or [e for e in observations if e["league"]!=r["league"] and family(e["league"])==family(r["league"]) and same_fixture(r,e)]
        if len(matches)!=1:continue
        e=matches[0]
        if e.get("status") not in ("scheduled","live","final","inactive"):continue
        # Final scores are certified by settle(), not by this display observation.
        if e["status"]=="final":continue
        old=r.get("live_status",{})
        if old.get("state")=="live" and e["status"]=="scheduled":continue
        r["live_status"]={"state":e["status"],"home":e.get("home_score"),"away":e.get("away_score"),
                          "detail":e.get("status_detail"),"observed_at":now,"source":e.get("source")}
        # Retain exact observed in-play snapshots for future independent research.
        # These are observed polling times, not event/action timestamps. No model
        # estimates or historical observations are reconstructed.
        h,a=e.get("home_score"),e.get("away_score")
        if e["status"]=="live" and moment(now)>=moment(r["start"]) and type(h) is int and type(a) is int and min(h,a)>=0:
            samples=r.setdefault("live_observations",[])
            sample={"home":h,"away":a,"detail":e.get("status_detail"),"observed_at":now,"source":e.get("source")}
            if len(samples)<48 and (not samples or moment(now)>moment(samples[-1]["observed_at"])):
                samples.append(sample)

def fixed_rows(previous, current, ledger):
    """Preserve exact order/membership; only refresh corresponding observations."""
    lookup={r["key"]:r for r in current if r.get("key")}
    out=[]
    for old in previous.get("matches",[]):
        k=old.get("key")
        fresh=lookup.get(k) or ledger.get(k)
        if fresh:
            row={**old}
            # Only result/status/quote observations may change inside an edition.
            for field in ("settled","inactive","superseded_by","settlement_corrections","live_status","display_history","current_fixture_verified","quote","quote_observations","availability_observations","news","news_flag"):
                if field in fresh:row[field]=fresh[field]
                elif field=="inactive" and fresh.get("settled"):row.pop(field,None)
            # Match market probabilities remain byte-identical; actuals only.
            actuals={m["id"]:m.get("actual") for m in fresh.get("markets",[]) if "actual" in m}
            row["markets"]=[{**m,**({"actual":actuals[m["id"]]} if m["id"] in actuals else {})} for m in old.get("markets",[])]
            if old.get("builder"):
                actuals={c["id"]:c["actual"] for c in (fresh.get("builder") or {}).get("combinations",[]) if "actual" in c}
                row["builder"]={**old["builder"],"combinations":[{**c,**({"actual":actuals[c["id"]]} if c["id"] in actuals else {})} for c in old["builder"]["combinations"]]}
            out.append(row)
        else:out.append(old)
    return out

def fixed_cards(previous, ledger):
    index={(t.get("date"),t.get("kind","standard"),t.get("tier"),t.get("slot",1),t.get("minimum_quoted_decimal")):t for t in ledger.values()}
    return [{**c,**({"status":index[k]["status"]} if c.get("legs") and k in index else {})} for c in previous
            for k in [(c.get("date"),c.get("kind","standard"),c.get("tier"),c.get("slot",1),c.get("minimum_quoted_decimal"))]]

def explorer(day, forecasts, missing, observations, previous, now):
    """Retain all observed fixtures for the local day; no retrospective forecast."""
    from .feed import TZ
    def in_day(e):return moment(e["start"]).astimezone(TZ).date().isoformat()==day
    def equivalent(a,b):
        return ((a["league"]==b["league"] or (a["sport"]==b["sport"]=="football" and "espn:all" in (a["league"],b["league"]) and all(x.get("source","").startswith("ESPN") for x in (a,b)))) and str(a["id"])==str(b["id"]) and str(a["home_id"])==str(b["home_id"]) and str(a["away_id"])==str(b["away_id"])) or same_fixture(a,b)
    out=[]
    initial=previous.get("unavailable",[]) if previous.get("date")==day else []
    for e in [*initial,*missing,*observations]:
        if not in_day(e) or any(equivalent(e,r) for r in forecasts):continue
        reason=e.get("reason") or ("No pre-match forecast recorded." if e["status"] in ("live","final","inactive") or moment(e["start"])<=moment(now) else "Fixture listed; model evidence not yet sufficient.")
        index=next((i for i,r in enumerate(out) if equivalent(e,r)),None)
        row={**e,"reason":reason,"observed_at":now}
        if index is None:out.append(row)
        else:
            old=out[index]
            if old["status"]=="final" and e["status"]!="final" or old["status"]=="live" and e["status"]=="scheduled":continue
            out[index]={**old,**row}
    return sorted(out,key=lambda r:r["start"])
