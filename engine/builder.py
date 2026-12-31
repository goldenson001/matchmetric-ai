"""Same-game football combinations evaluated on a single score distribution.
No bookmaker odds are inferred; fair decimal is an analytical probability transform.
"""
from collections import defaultdict
from functools import lru_cache
from .evidence import qualify
from .identity import family, moment, signature

# Each definition is a fixed, auditable binary event; no logically redundant
# pairs such as BTTS yes + over 1.5, or contradictory combinations.
BASES=(("result","home","Home win"),("result","draw","Draw"),("result","away","Away win"),
       ("dc_1X","yes","Home or draw"),("dc_X2","yes","Away or draw"))
EXTRAS=(("btts","yes","BTTS yes",None),("btts","no","BTTS no",None),
        ("total_1.5","yes","Over 1.5 goals",1.5),("total_2.5","yes","Over 2.5 goals",2.5),
        ("total_3.5","no","Under 3.5 goals",3.5))
TEMPLATES={}
for m,o,label in BASES:
    for m2,o2,label2,line in EXTRAS:
        # Draw + BTTS no is 0-0, still a valid but highly restrictive combination.
        key=f"{m}:{o}+{m2}:{o2}"
        TEMPLATES[key]=[{"market_id":m,"outcome_id":o,"label":label},
                        {"market_id":m2,"outcome_id":o2,"label":label2,**({"line":line} if line is not None else {})}]

def matches(components,h,a):
    from .model import actual
    return all(actual({"id":c["market_id"],"line":c.get("line")},h,a)==c["outcome_id"] for c in components)

@lru_cache(maxsize=256)
def matching_templates(h,a):
    return tuple(k for k,c in TEMPLATES.items() if matches(c,h,a))

def probabilities(context,power=1.0):
    from .model import football_score_matrix
    matrix=football_score_matrix(context,power)
    out=dict.fromkeys(TEMPLATES,0.0)
    for h,a,p in matrix:
        for key in matching_templates(h,a):out[key]+=p
    return out

def build_forecast(context,power,report,generated,model_name,version):
    data=[]
    for key,p in probabilities(context,power).items():
        evidence=report.get("builder_markets",{}).get(key,{})
        data.append({"id":key,"components":TEMPLATES[key],"p":round(p,6),
                     "fair_decimal":round(1/p,3) if p>0 else None,"validation":evidence})
    return {"forecast_at":generated,"model":model_name,"model_version":version,"calibration_power":power,
            "context":{k:context[k] for k in ("home_mu","away_mu","home_matches","away_matches")},
            "combinations":data}

def settle_forecast(row,h,a):
    if not row.get("builder"):return
    for combo in row["builder"]["combinations"]:
        combo["actual"]=matches(combo["components"],h,a)

def select_tickets(rows,day,ledger,active_keys,now):
    options=[]
    for r in rows:
        b=r.get("builder")
        if not b or b.get("calibration_power",1.0)!=1.0 or r["key"] not in active_keys or r.get("settled") or r.get("inactive") or r.get("news_flag"):continue
        if moment(now)>=moment(r["start"]) or moment(b["forecast_at"])>=moment(r["start"]):continue
        if min(b["context"]["home_matches"],b["context"]["away_matches"])<7:continue
        for c in b["combinations"]:
            evidence=c["validation"]
            if evidence.get("n",0)<20 or c["id"]=="result:draw+total_1.5:yes":continue
            gate=qualify(evidence,"yes",c["p"])
            if not gate:continue
            options.append({"event_key":r["key"],"home":r["home"],"away":r["away"],"sport":r["sport"],
                "league":r["league_name"],"start":r["start"],"market":"Same-match combination","market_id":"builder",
                "outcome_id":c["id"],"outcome":" + ".join(x["label"] for x in c["components"]),
                "components":c["components"],"p":c["p"],"fair_decimal":c["fair_decimal"],"quote":None,
                "holdout_events":gate["n"],"historical_success":gate["observed"],"qualification":gate,
                "fixture_signature":signature(r),"forecast_at":b["forecast_at"]})
    cards=[]
    for tier,label,low,high in (("conservative","Higher confidence builder",.65,1.001),
                                 ("balanced","Balanced builder",.50,.65),("higher","Higher-risk builder",.35,.50)):
        k=f"{day}:builder:{tier}"
        if k in ledger:cards.append(ledger[k]);continue
        picked=[];used=set()
        for x in sorted((x for x in options if low<=x["p"]<high),key=lambda x:(x["p"],x["holdout_events"]),reverse=True):
            participants={(x["sport"],t) for t in x["fixture_signature"][2:]}
            if x["event_key"] in used or participants&used:continue
            picked.append(x);used.add(x["event_key"]);used|=participants
            if len(picked)==2:break
        card={"kind":"builder","tier":tier,"label":label,"date":day,"target_min":low,"target_max":min(high,1),
              "legs":picked if len(picked)==2 else [],"status":"unavailable"}
        if len(picked)<2:
            card["reason"]="Fewer than two distinct fixtures with sufficient combination-specific evidence. No ticket forced."
        else:
            p=picked[0]["p"]*picked[1]["p"]
            card.update({"status":"pending","generated_at":now,"joint_estimate":p,
                         "fair_decimal":round(1/p,3),"quoted_combined_decimal":None,
                         "dependence_lower_bound":max(0,picked[0]["p"]+picked[1]["p"]-1),
                         "dependence_upper_bound":min(x["p"] for x in picked)})
            ledger[k]=card
        cards.append(card)
    return cards

def combo_performance(rows):
    by=defaultdict(list)
    for r in rows:
        for c in r.get("builder",{}).get("combinations",[]):
            if "actual" in c:by[c["id"]].append((c["p"],c["actual"]))
    return {k:{"n":len(v),"observed":sum(y for _,y in v)/len(v),
               "mean_probability":sum(p for p,_ in v)/len(v),
               "brier":sum((p-y)**2 for p,y in v)/len(v)} for k,v in by.items()}
