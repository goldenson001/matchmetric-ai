"""Prospective halftime shadow model; deliberately never issues wagering alerts."""
import math
from .identity import moment
from .model import football_score_matrix

VERSION="halftime-poisson-shadow-v1"
HALFTIME={"ht","halftime","half time","half-time"}

def forecast(row,sample):
    """Use only the original pre-match means and a contemporaneous explicit HT score."""
    try:
        if row["sport"]!="football" or row.get("settled") or row.get("inactive") or row.get("superseded_by"):return None
        if sample.get("source")!="ESPN public scoreboard" or sample.get("detail","").strip().lower() not in HALFTIME:return None
        time=moment(sample["observed_at"]);start=moment(row["start"])
        if not moment(row["forecast_at"])<start<=time or not 35<=((time-start).total_seconds()/60)<=85:return None
        h,a=sample["home"],sample["away"]
        if type(h) is not int or type(a) is not int or min(h,a)<0:return None
        mu=[row["context"][k] for k in ("home_mu","away_mu")]
        if not all(type(v) in (float,int) and math.isfinite(v) and 0<v<=8 for v in mu):return None
    except (KeyError,ValueError,TypeError,AttributeError):return None
    # Fixed half-match exposure; model is deliberately not promoted based on backfilled scores.
    mat=football_score_matrix({"home_mu":mu[0]/2,"away_mu":mu[1]/2})
    result={k:0. for k in ("home","draw","away")};goal=0.
    for x,y,p in mat:
        result["home" if h+x>a+y else "away" if h+x<a+y else "draw"]+=p
        if x+y>0:goal+=p
    return {"version":VERSION,"observed_at":sample["observed_at"],"home":h,"away":a,
            "result":result,"second_half_goal":goal,"market_prices":None,"research_only":True}

def capture(ledger,sample_now):
    for row in ledger.values():
        if row.get("halftime_shadow"):continue
        samples=row.get("live_observations",[])
        # Never construct an old forecast from previously archived snapshots.
        if samples and samples[-1].get("observed_at")==sample_now:
            prediction=forecast(row,samples[-1])
            if prediction:row["halftime_shadow"]=prediction

def evaluate(ledger):
    recorded=0;settled=0;inconsistent=0;loss=base_loss=correct=goals_loss=0.
    for row in ledger.values():
        p=row.get("halftime_shadow")
        if not p or row.get("superseded_by"):continue
        recorded+=1
        final=row.get("settled")
        if not final:continue
        h,a=final["home"],final["away"]
        if h<p["home"] or a<p["away"] or moment(p["observed_at"])>=moment(final["settled_at"]):
            inconsistent+=1;continue
        y="home" if h>a else "away" if h<a else "draw"
        settled+=1;correct+=int(max(p["result"],key=p["result"].get)==y)
        loss+=sum((v-int(k==y))**2 for k,v in p["result"].items())/3
        pre=next((m for m in row["markets"] if m["id"]=="result"),None)
        if pre:base_loss+=sum((o["p"]-int(o["id"]==y))**2 for o in pre["outcomes"])/3
        goals_loss+=(p["second_half_goal"]-int(h+a>p["home"]+p["away"]))**2
    return {"version":VERSION,"recorded":recorded,"settled":settled,"inconsistent":inconsistent,
            "result_accuracy":correct/settled if settled else None,"result_brier":loss/settled if settled else None,
            "prematch_brier":base_loss/settled if settled else None,"second_half_goal_brier":goals_loss/settled if settled else None,
            "alert_status":"research_only","reason":"No independently validated in-play prices, model or joint ticket performance."}
