"""Unique immutable daily ticket slots and conservative disjoint cohorts."""
from collections import defaultdict
from math import prod
MAX_PER_TIER=3
def participants(leg):
    sig=leg.get("fixture_signature")
    if sig:return {(sig[0],x) for x in sig[2:]}
    # Legacy ticket fallback; never silently treat an unknown fixture as independent.
    from .identity import normalize
    return {(leg.get("sport"),normalize(leg.get(s,""))) for s in ("home","away")}
def compose(options,day,ledger,kind,tiers,now):
    used=set()
    for t in ledger.values():
        if t.get("date")==day and t.get("kind","standard")==kind:
            for leg in t["legs"]:used.add(leg["event_key"]);used.update(participants(leg))
    cards=[]
    for tier,label,low,high,n in tiers:
        prefix=day+":"+("" if kind=="standard" else kind+":")+tier
        ranked=sorted((x for x in options if low<=x["p"]<high),key=lambda x:(-x["qualification"]["wilson_lower"],-x["p"],x["event_key"],x["outcome_id"]))
        before=len(cards)
        for slot in range(1,MAX_PER_TIER+1):
            key=prefix if slot==1 else prefix+":"+str(slot)
            if key in ledger:cards.append(ledger[key]);continue
            picked=[];temp=set(used)
            for x in ranked:
                p=participants(x)
                if x["event_key"] in temp or p&temp:continue
                picked.append(x);temp.add(x["event_key"]);temp.update(p)
                if len(picked)==n:break
            if len(picked)<2:break
            used=temp
            probability=prod(x["p"] for x in picked)
            quote=[x.get("quote") for x in picked]
            price=round(prod(q["decimal"] for q in quote),3) if all(quote) and len({q["provider"] for q in quote})==1 else None
            card={"kind":kind,"tier":tier,"slot":slot,"label":label+(" · "+str(slot) if slot>1 else ""),"date":day,"generated_at":now,"legs":picked,"status":"pending","target_min":low,"target_max":min(1,high),"joint_estimate":probability,"fair_decimal":round(1/probability,3),"quoted_combined_decimal":price,"dependence_lower_bound":max(0,sum(x["p"] for x in picked)-len(picked)+1),"dependence_upper_bound":min(x["p"] for x in picked)}
            ledger[key]=card;cards.append(card)
        if len(cards)==before:cards.append({"kind":kind,"tier":tier,"label":label,"legs":[],"date":day,"status":"unavailable","target_min":low,"target_max":min(1,high),"reason":"Insufficient distinct fixtures with qualified evidence. No ticket forced."})
    return cards
def portfolio(tickets):
    """Count eligible days and any-win days, not a fictional independent portfolio probability."""
    groups=defaultdict(list)
    for t in tickets:
        if t.get("date") and t.get("legs"):groups[(t["date"],t.get("kind","standard"))].append(t)
    by=defaultdict(lambda:{"days_complete":0,"days_any_win":0,"tickets_settled":0,"days_pending":0})
    for (_,kind),ts in groups.items():
        v=by[kind];settled=[t for t in ts if t.get("status") in ("won","lost")]
        v["tickets_settled"]+=len(settled)
        if any(t.get("status")=="pending" for t in ts):v["days_pending"]+=1;continue
        if not settled:continue
        v["days_complete"]+=1;v["days_any_win"]+=any(t["status"]=="won" for t in settled)
    return dict(by)
