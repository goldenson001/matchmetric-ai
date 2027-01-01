"""Unique immutable daily ticket slots and conservative disjoint cohorts."""
from collections import defaultdict
from math import prod,isfinite
import datetime as dt
from .identity import moment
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
def verified_quotes(leg,now):
    """Only explicit pre-start quotes, with source timestamps at most two hours old."""
    out={}
    for q in [*(leg.get("quote_options") or []),leg.get("quote")]:
        if not q:continue
        try:
            price=q["decimal"];time=moment(q["observed_at"]);at=moment(now)
            if type(price) not in (int,float) or not isfinite(price) or not 1<price<=1000 or not str(q["provider"]).endswith(" via The Odds API"):continue
            if not dt.timedelta(0)<=at-time<=dt.timedelta(hours=2) or not at<moment(leg["start"]):continue
            if q["provider"] not in out or time>moment(out[q["provider"]]["observed_at"]):out[q["provider"]]=q
        except (KeyError,ValueError,TypeError):continue
    return out

def priced_pair(a,b,minimum,now):
    first,second=verified_quotes(a,now),verified_quotes(b,now)
    pairs=[]
    for provider in first.keys()&second.keys():
        x,y=first[provider],second[provider]
        value=x["decimal"]*y["decimal"]
        if value>=minimum:pairs.append((value,provider,x,y))
    if not pairs:return None
    _,_,x,y=max(pairs,key=lambda v:(v[0],v[1]))
    return [{**{k:v for k,v in leg.items() if k!="quote_options"},"quote":q} for leg,q in ((a,x),(b,y))]

def joint_pair(ranked,used,low,high,minimum=None,now=None):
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
            picked=priced_pair(a,b,minimum,now) if minimum is not None else [a,b]
            if not picked:continue
            score=(ea*eb,wa*wb,history_rank(a)*history_rank(b),joint)
            if best_score is None or score>best_score:best=picked;best_score=score
    return best or []

def participants(leg):
    sig=leg.get("fixture_signature")
    if sig:return {(sig[0],x) for x in sig[2:]}
    # Legacy ticket fallback; never silently treat an unknown fixture as independent.
    from .identity import normalize
    return {(leg.get("sport"),normalize(leg.get(s,""))) for s in ("home","away")}
def compose(options,day,ledger,kind,tiers,now,minimum=None):
    used=set()
    for t in ledger.values():
        if t.get("date")==day and t.get("kind","standard")==kind and (minimum is None or t.get("minimum_quoted_decimal")==minimum):
            for leg in t["legs"]:used.add(leg["event_key"]);used.update(participants(leg))
    cards=[]
    for tier,label,low,high,n,*floor in tiers:
        prefix=day+":"+("" if kind=="standard" else kind+":")+tier+(":priced2" if minimum is not None else "")
        ranked=sorted((x for x in options if (x["p"]>=floor[0] if floor else low<=x["p"]<high) and (not x.get("allowed_tiers") or tier in x["allowed_tiers"])),key=lambda x:(-x["qualification"]["wilson_lower"],-history_rank(x),-x["p"],x["event_key"],x["outcome_id"]))
        before=len(cards)
        for slot in range(1,MAX_PER_TIER+1):
            key=prefix if slot==1 else prefix+":"+str(slot)
            if key in ledger:cards.append(ledger[key]);continue
            picked=joint_pair(ranked,used,low,high,minimum,now) if floor else []
            temp=set(used)
            if not floor:
                for x in ranked:
                    p=participants(x)
                    if x["event_key"] in temp or p&temp:continue
                    picked.append(x);temp.add(x["event_key"]);temp.update(p)
                    if len(picked)==n:break
            if len(picked)<2 or (floor and len(picked)!=n) or (minimum is not None and not floor):break
            for x in picked:temp.add(x["event_key"]);temp.update(participants(x))
            used=temp
            probability=prod(x["p"] for x in picked)
            quote=[x.get("quote") for x in picked]
            price=round(prod(q["decimal"] for q in quote),3) if all(quote) and len({q["provider"] for q in quote})==1 else None
            card={"kind":kind,"tier":tier,"slot":slot,"label":label+(" · "+str(slot) if slot>1 else ""),"date":day,"generated_at":now,"legs":picked,"status":"pending","target_min":low,"target_max":min(1,high),"joint_estimate":probability,"fair_decimal":round(1/probability,3),"quoted_combined_decimal":price,"dependence_lower_bound":max(0,sum(x["p"] for x in picked)-len(picked)+1),"dependence_upper_bound":min(x["p"] for x in picked)}
            if floor:card.update({"policy_version":STANDARD_POLICY_VERSION if kind=="standard" else POLICY_VERSION,"threshold_basis":"joint","min_leg_probability":floor[0]})
            if minimum is not None:card["minimum_quoted_decimal"]=minimum
            ledger[key]=card;cards.append(card)
        if len(cards)==before:cards.append({"kind":kind,"tier":tier,"label":label,"legs":[],"date":day,"status":"unavailable","target_min":low,"target_max":min(1,high),"reason":f"{len({x['event_key'] for x in ranked})} evidence-qualified fixtures meet the leg floor; no unused pair meets this joint band. No ticket forced.",**({"policy_version":STANDARD_POLICY_VERSION if kind=="standard" else POLICY_VERSION,"threshold_basis":"joint","min_leg_probability":floor[0]} if floor else {})})
        if minimum is not None and cards and not cards[-1].get("legs") and cards[-1].get("tier")==tier:
            cards[-1]["minimum_quoted_decimal"]=minimum
            cards[-1]["reason"]="No unused evidence-qualified pair with fresh same-bookmaker prices totaling at least %.2f. No model-fair or unquoted ticket substituted."%minimum
    return cards
MAX_ADAPTIVE_LEGS=4
def adaptive_quoted(ranked,used,low,high,minimum,now):
    """Search common-bookmaker combinations, shortest qualifying ticket first.
    Bound search width per book/depth; evidence ranking remains primary."""
    from collections import defaultdict
    books=defaultdict(list)
    for x in ranked:
        ps=participants(x)
        if x["event_key"] in used or ps&used:continue
        for provider,q in verified_quotes(x,now).items():
            books[provider].append(({**{k:v for k,v in x.items() if k not in ("quote","quote_options")},"quote":q},ps))
    best={}
    for provider,opts in books.items():
        # Beam states: picks, participants, IDs, probability, price, evidence, Wilson, next index.
        beam=[([],set(),set(),1.,1.,1.,1.,0)]
        for depth in range(1,MAX_ADAPTIVE_LEGS+1):
            next_beam=[]
            for legs,ps,ids,p,price,e,w,start in beam:
                for j in range(start,len(opts)):
                    x,xps=opts[j]
                    if x["event_key"] in ids or ps&xps:continue
                    jp=p*x["p"]
                    if jp<low:continue
                    qp=price*x["quote"]["decimal"]
                    ep=e*min(x["p"],x["qualification"].get("observed",x["p"]))
                    wp=w*x["qualification"]["wilson_lower"]
                    chosen=legs+[x]
                    if depth>=2 and jp<high and qp>=minimum:
                        score=(ep,wp,prod(history_rank(v) for v in chosen),-abs(qp-minimum),jp)
                        if depth not in best or score>best[depth][0]:best[depth]=(score,chosen)
                    if depth<MAX_ADAPTIVE_LEGS:
                        next_beam.append((chosen,ps|xps,ids|{x["event_key"]},jp,qp,ep,wp,j+1))
            if depth in best:break
            # Keep both high-evidence and near-target alternatives in bounded search.
            by_e=sorted(next_beam,key=lambda v:(v[5],v[6],v[4]),reverse=True)[:300]
            by_price=sorted(next_beam,key=lambda v:(min(v[4],minimum),v[5],v[6]),reverse=True)[:300]
            beam=list({tuple((x["event_key"],x["outcome_id"]) for x in v[0]):v for v in by_e+by_price}.values())
            if not beam:break
    return best[min(best)][1] if best else []

def compose_daily(options,day,ledger,kind,tiers,now,target=2.0):
    """Retain all issued daily tickets; fill remaining slots without changing them.
    Target is a quoted-price preference, not a reason to suppress valid forecasts."""
    existing=[t for t in ledger.values() if t.get("date")==day and t.get("kind","standard")==kind]
    used=set()
    for t in existing:
        for x in t["legs"]:used.add(x["event_key"]);used.update(participants(x))
    cards=[]
    for tier,label,low,high,n,*floor in tiers:
        issued=[t for t in existing if t.get("tier")==tier]
        cards.extend(issued)
        if not floor:continue
        ranked=sorted((x for x in options if x["p"]>=floor[0] and (not x.get("allowed_tiers") or tier in x["allowed_tiers"])),
                      key=lambda x:(-x["qualification"]["wilson_lower"],-history_rank(x),-x["p"],x["event_key"],x["outcome_id"]))
        slots={t.get("slot",1) for t in issued}
        for slot in (s for s in range(1,MAX_PER_TIER+1) if s not in slots):
            picked=adaptive_quoted(ranked,used,low,high,target,now)
            if not picked:
                # The original evidence-qualified pair remains useful as a forecast,
                # but is not advertised as having reached the bookmaker odds target.
                picked=joint_pair(ranked,used,low,high)
                if not picked:break
                picked=priced_pair(*picked,0,now) or [{**{k:v for k,v in x.items() if k not in ("quote","quote_options")},"quote":None} for x in picked]
            p=prod(x["p"] for x in picked)
            quote=[x.get("quote") for x in picked]
            price=prod(q["decimal"] for q in quote) if all(quote) else None
            card={"kind":kind,"tier":tier,"slot":slot,"label":label+(" · "+str(slot) if slot>1 else ""),"date":day,"generated_at":now,
                  "legs":picked,"status":"pending","target_min":low,"target_max":min(1,high),"joint_estimate":p,"fair_decimal":round(1/p,3),
                  "quoted_combined_decimal":round(price,3) if price is not None else None,"target_quoted_decimal":target,
                  "dependence_lower_bound":max(0,sum(x["p"] for x in picked)-len(picked)+1),"dependence_upper_bound":min(x["p"] for x in picked),
                  "threshold_basis":"joint","min_leg_probability":floor[0],"policy_version":"adaptive-target-v1"}
            if price is not None and price>=target:card["minimum_quoted_decimal"]=target
            key=day+":"+kind+":"+tier+":adaptive:"+str(slot)
            ledger[key]=card;cards.append(card)
            for x in picked:used.add(x["event_key"]);used.update(participants(x))
        if not any(t.get("tier")==tier for t in cards):
            cards.append({"kind":kind,"tier":tier,"label":label,"legs":[],"date":day,"status":"unavailable","target_min":low,"target_max":min(1,high),
                          "threshold_basis":"joint","min_leg_probability":floor[0],"target_quoted_decimal":target,
                          "reason":"No unused evidence-qualified combination meets this risk band. No ticket forced."})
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
