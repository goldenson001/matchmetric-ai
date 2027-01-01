"""Experimental corner-combination mega forecasts; immutable and never priced."""
from math import prod
from . import expanded, evidence, tickets
from .identity import moment, signature

MIN_LEGS=5
MAX_LEGS=8
MIN_P=.65
KIND="corner_mega"
VERSION="corner-mega-research-v1"

def select(rows,day,ledger,active_keys,now,replay):
    key=day+":"+KIND
    if key in ledger:return [ledger[key]]
    candidates=[]
    for row in rows:
        if row.get("sport")!="football" or row.get("settled") or row.get("inactive") or row.get("news_flag"):continue
        if row["key"] not in active_keys or row.get("current_fixture_verified") is False or moment(row["start"])<=moment(now):continue
        for m in row.get("expanded_markets",[]):
            if m["id"] not in expanded.CORNER_COMBOS or not moment(m["forecast_at"])<=moment(now):continue
            p=next(x["p"] for x in m["outcomes"] if x["id"]=="yes")
            if p<MIN_P:continue
            gate=evidence.qualify(replay.get(m["id"]), "yes",p)
            if not gate:continue
            gate["source"]="pooled chronological corner-stat replay (research)"
            candidates.append({"event_key":row["key"],"home":row["home"],"away":row["away"],"sport":"football","league":row["league_name"],
                               "start":row["start"],"market":"Corner combination","market_id":m["id"],"outcome_id":"yes","outcome":m["label"],
                               "p":p,"quote":None,"qualification":gate,"fixture_signature":signature(row),"forecast_at":m["forecast_at"]})
    used=set();picked=[]
    for x in sorted(candidates,key=lambda x:(-x["qualification"]["wilson_lower"],-min(x["p"],x["qualification"]["observed"]),-x["p"],x["event_key"],x["market_id"])):
        ps=tickets.participants(x)
        if x["event_key"] in used or ps&used:continue
        picked.append(x);used.add(x["event_key"]);used.update(ps)
        if len(picked)==MAX_LEGS:break
    base={"kind":KIND,"tier":"higher","label":"Corner combo mega · experimental","date":day,"policy_version":VERSION,"research_only":True}
    if len(picked)<MIN_LEGS:
        return [{**base,"legs":[],"status":"unavailable","qualified_fixtures":len(picked),
                 "reason":f"{len(picked)} distinct evidence-qualified fixtures; at least {MIN_LEGS} needed. No forced ticket."}]
    probability=prod(x["p"] for x in picked)
    card={**base,"slot":1,"generated_at":now,"legs":picked,"status":"pending","joint_estimate":probability,
          "fair_decimal":round(1/probability,3),"quoted_combined_decimal":None,
          "dependence_lower_bound":max(0,sum(x["p"] for x in picked)-len(picked)+1),"dependence_upper_bound":min(x["p"] for x in picked)}
    ledger[key]=card
    return [card]
