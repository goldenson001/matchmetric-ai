"""Same-game football combinations evaluated on a single score distribution.
No bookmaker odds are inferred; fair decimal is an analytical probability transform.
"""
from collections import defaultdict
from functools import lru_cache
from .evidence import qualify
from .identity import family, moment, signature
from .tickets import compose, POLICIES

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

# Requested explicit combinations (existing template IDs remain immutable).
TEMPLATES["dc_12:yes+btts:yes"]=[{"market_id":"dc_12","outcome_id":"yes","label":"Either team wins"},{"market_id":"btts","outcome_id":"yes","label":"BTTS yes"}]
TEMPLATES["btts:yes+total_2.5:yes"]=[{"market_id":"btts","outcome_id":"yes","label":"BTTS yes"},{"market_id":"total_2.5","outcome_id":"yes","label":"Over 2.5 goals","line":2.5}]
WIN_KEYS={"result:home+btts:yes","result:away+btts:yes"}
DC_KEYS={"dc_1X:yes+btts:yes","dc_X2:yes+btts:yes","dc_12:yes+btts:yes"}
OVER_KEYS={"btts:yes+total_2.5:yes"}
def extend_forecast(row,now):
    """Derive only new outcomes from the original frozen distribution, before kickoff.
    Missing legacy evidence remains missing, and these derived outcomes cannot qualify."""
    b=row.get("builder")
    if not b or row.get("settled") or row.get("inactive") or moment(now)>=moment(row["start"]):return
    existing={c["id"] for c in b["combinations"]}
    if existing>=TEMPLATES.keys():return
    for k,p in probabilities(b["context"],b.get("calibration_power",1.0)).items():
        if k not in existing:b["combinations"].append({"id":k,"components":TEMPLATES[k],"p":round(p,6),"fair_decimal":round(1/p,3) if p else None,"validation":{},"derived_at":now})
def refresh_evidence(row,report,now):
    """Attach separately timestamped historical evidence, never rewrite locked forecasts."""
    if row.get("settled") or row.get("inactive") or moment(now)>=moment(row["start"]):return
    def merge(old,new):
        return {**{k:v for k,v in old.items() if k not in ("historical_confidence_bins","historical_source","historical_bin_sources")},**{k:new[k] for k in ("historical_confidence_bins","historical_source","historical_bin_sources") if k in new}}
    if row.get("model")==report.get("model") and row.get("calibration_power",1.0)==report.get("calibration_power",1.0):
        base=row.get("validation",{})
        extra=report.get("markets",{})
        row["eligibility_validation"]={**base,"markets":{k:merge(base.get("markets",{}).get(k,{}),extra.get(k,{})) for k in set(base.get("markets",{}))|set(extra)},"assessed_at":now}
    b=row.get("builder")
    if not b or b.get("model")!=report.get("model") or b.get("calibration_power",1.0)!=report.get("calibration_power",1.0):return
    for c in b["combinations"]:
        extra=report.get("builder_markets",{}).get(c["id"],{})
        c["eligibility_validation"]=merge(c.get("validation",{}),extra)
        c["eligibility_assessed_at"]=now
        c["qualification"]=qualify(c["eligibility_validation"],"yes",c["p"])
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
                     "fair_decimal":round(1/p,3) if p>0 else None,"validation":evidence,"qualification":qualify(evidence,"yes",round(p,6)) if power==report.get("calibration_power",1.0) else None})
    return {"forecast_at":generated,"validation_protocol":report.get("validation_protocol"),"model":model_name,"model_version":version,"calibration_power":power,
            "context":{k:context[k] for k in ("home_mu","away_mu","home_matches","away_matches")},
            "combinations":data}

def settle_forecast(row,h,a):
    if not row.get("builder"):return
    for combo in row["builder"]["combinations"]:
        combo["actual"]=matches(combo["components"],h,a)

def candidates(rows,active_keys,now):
    options=[]
    for r in rows:
        b=r.get("builder")
        if not b or r["key"] not in active_keys or r.get("settled") or r.get("inactive") or r.get("news_flag"):continue
        if moment(now)>=moment(r["start"]) or moment(b["forecast_at"])>=moment(r["start"]):continue
        if min(b["context"]["home_matches"],b["context"]["away_matches"])<7:continue
        for c in b["combinations"]:
            evidence=c.get("eligibility_validation",c["validation"])
            if c["id"]=="result:draw+total_1.5:yes":continue
            gate=qualify(evidence,"yes",c["p"])
            if b.get("calibration_power",1.0)!=1.0 and not c.get("qualification"):continue
            if not gate:continue
            options.append({"event_key":r["key"],"home":r["home"],"away":r["away"],"sport":r["sport"],
                "league":r["league_name"],"start":r["start"],"market":"Same-match combination","market_id":"builder",
                "outcome_id":c["id"],"outcome":" + ".join(x["label"] for x in c["components"]),
                "components":c["components"],"p":c["p"],"fair_decimal":c["fair_decimal"],"quote":None,
                "holdout_events":gate["n"],"historical_success":gate["observed"],"qualification":gate,
                "fixture_signature":signature(r),"forecast_at":b["forecast_at"]})
    return options

def select_tickets(rows,day,ledger,active_keys,now,minimum=None):
    from .history_review import filter_legs
    from .tickets import compose_daily
    options=filter_legs(candidates(rows,active_keys,now),rows)
    if minimum is not None:return compose_daily(options,day,ledger,"builder",POLICIES["builder"],now,target=minimum)
    return compose(options,day,ledger,"builder",POLICIES["builder"],now)
def select_btts_win(rows,day,ledger,active_keys,now,policy_evidence=None,minimum=None):
    """Live publication requires independent ticket-level evidence, not just
    per-combination hit rates. None is reserved for retrospective replay."""
    eligible=True
    if policy_evidence is not None:
        v=policy_evidence
        eligible=v.get("n",0)>=30 and v.get("observed",0)>=v.get("mean_estimate",1)-.08
    options=[x for x in candidates(rows,active_keys,now) if x["outcome_id"] in WIN_KEYS] if eligible else []
    from .history_review import filter_legs
    from .tickets import compose_daily
    options=filter_legs(options,rows)
    cards=compose_daily(options,day,ledger,"btts_win",POLICIES["btts_win"],now,target=minimum) if minimum is not None else compose(options,day,ledger,"btts_win",POLICIES["btts_win"],now)
    if not eligible:
        for card in cards:
            if not card["legs"]:
                card["reason"]="Experimental BTTS+win ticket policy has insufficient or underperforming whole-ticket validation. Individual match combinations remain visible."
    return cards

def combo_performance(rows):
    by=defaultdict(list)
    for r in rows:
        for c in (r.get("builder") or {}).get("combinations",[]):
            if "actual" in c:by[c["id"]].append((c["p"],c["actual"]))
    return {k:{"n":len(v),"observed":sum(y for _,y in v)/len(v),
               "mean_probability":sum(p for p,_ in v)/len(v),
               "brier":sum((p-y)**2 for p,y in v)/len(v)} for k,v in by.items()}
