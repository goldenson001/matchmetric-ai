"""Unique immutable daily ticket slots and conservative disjoint cohorts."""
from collections import defaultdict
from math import prod
from .history_review import rank as history_rank
MAX_PER_TIER=3
# Whole-ticket model product bands. Two distinct events, with minimum
# individual probabilities; evidence checks remain a separate mandatory gate.
POLICY_VERSION="joint-v1"
STANDARD_POLICY_VERSION="joint-v2"
POLICIES={
    "standard":[("conservative","Conservative",.65,1.001,2,.75),("balanced","Balanced",.55,.65,2,.65),("higher","Higher risk",.40,.55,2,.55)],
    "builder":[("conservative","Higher confidence builder",.40,1.001,2,.50),("balanced","Balanced builder",.25,.40,2,.40),("higher","Higher-risk builder",.12,.25,2,.30)],
    "btts_win":[("special","BTTS + win · experimental",.12,1.001,2,.30)],
}
def joint_pair(ranked,used,low,high):
    """Select best disjoint pair by evidence-adjusted ranking, not price or
    forced risk label. Both markets must already have qualified evidence."""
    options=[]
    for x in ranked:
        ps=participants(x)
        if x["event_key"] in used or ps&used:continue
        options.append((x,ps,min(x["p"],x["qualification"].get("observed",x["p"])),x["qualification"]["wilson_lower"]))
    best=None; best_score=None
    for i,(a,pa,ea,wa) in enumerate(options):
        for b,pb,eb,wb in options[i+1:]:
            joint=a["p"]*b["p"]
            if not low<=joint<high or a["event_key"]==b["event_key"] or pa&pb:continue
            # Shrink ranking for overconfidence. Not a calibrated joint estimator.
            score=(ea*eb,wa*wb,history_rank(a)*history_rank(b),joint)
            if best_score is None or score>best_score:best=[a,b];best_score=score
    return best or []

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
    for tier,label,low,high,n,*floor in tiers:
        prefix=day+":"+("" if kind=="standard" else kind+":")+tier
        ranked=sorted((x for x in options if (x["p"]>=floor[0] if floor else low<=x["p"]<high) and (not x.get("allowed_tiers") or tier in x["allowed_tiers"])),key=lambda x:(-x["qualification"]["wilson_lower"],-history_rank(x),-x["p"],x["event_key"],x["outcome_id"]))
        before=len(cards)
        for slot in range(1,MAX_PER_TIER+1):
            key=prefix if slot==1 else prefix+":"+str(slot)
            if key in ledger:cards.append(ledger[key]);continue
            picked=joint_pair(ranked,used,low,high) if floor else []
            temp=set(used)
            if not floor:
                for x in ranked:
                    p=participants(x)
                    if x["event_key"] in temp or p&temp:continue
                    picked.append(x);temp.add(x["event_key"]);temp.update(p)
                    if len(picked)==n:break
            if len(picked)<2 or (floor and len(picked)!=n):break
            for x in picked:temp.add(x["event_key"]);temp.update(participants(x))
            used=temp
            probability=prod(x["p"] for x in picked)
            quote=[x.get("quote") for x in picked]
            price=round(prod(q["decimal"] for q in quote),3) if all(quote) and len({q["provider"] for q in quote})==1 else None
            card={"kind":kind,"tier":tier,"slot":slot,"label":label+(" · "+str(slot) if slot>1 else ""),"date":day,"generated_at":now,"legs":picked,"status":"pending","target_min":low,"target_max":min(1,high),"joint_estimate":probability,"fair_decimal":round(1/probability,3),"quoted_combined_decimal":price,"dependence_lower_bound":max(0,sum(x["p"] for x in picked)-len(picked)+1),"dependence_upper_bound":min(x["p"] for x in picked)}
            if floor:card.update({"policy_version":STANDARD_POLICY_VERSION if kind=="standard" else POLICY_VERSION,"threshold_basis":"joint","min_leg_probability":floor[0]})
            ledger[key]=card;cards.append(card)
        if len(cards)==before:cards.append({"kind":kind,"tier":tier,"label":label,"legs":[],"date":day,"status":"unavailable","target_min":low,"target_max":min(1,high),"reason":f"{len({x['event_key'] for x in ranked})} evidence-qualified fixtures meet the leg floor; no unused pair meets this joint band. No ticket forced.",**({"policy_version":STANDARD_POLICY_VERSION if kind=="standard" else POLICY_VERSION,"threshold_basis":"joint","min_leg_probability":floor[0]} if floor else {})})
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
