"""Deterministic, time-ordered sports forecasting. No external model dependency."""
import math
import datetime as dt
from collections import defaultdict
from statistics import mean, pstdev

VERSION = "1.0.0"
PARAMS = [
    {"name": "balanced", "shrink": 6, "recent": 12, "h2h": .08},
    {"name": "recent", "shrink": 4, "recent": 7, "h2h": .06},
    {"name": "conservative", "shrink": 12, "recent": 18, "h2h": .03},
    {"name": "h2h-aware", "shrink": 8, "recent": 14, "h2h": .18},
]
def clip(x, a, b): return min(b,max(a,x))
def avg(xs, fallback): return mean(xs) if xs else fallback
def cdf(x): return .5*(1+math.erf(x/math.sqrt(2)))
def normal_over(line, mu, sd): return clip(1-cdf((line-mu)/max(sd,.01)),0,1)
def pmf(mu, n):
    out=[math.exp(-mu)]
    for k in range(1,n): out.append(out[-1]*mu/k)
    out.append(max(0,1-sum(out)))
    return out
def event_key(e): return e["league"]+":"+e["id"]
def score(e): return e.get("home_score"),e.get("away_score")
def valid(e):
    h,a=score(e)
    return e.get("status")=="final" and isinstance(h,(int,float)) and isinstance(a,(int,float)) and min(h,a)>=0
def team_games(events, team):
    return [e for e in events if team in (e["home_id"],e["away_id"])]
def goals_for(e, team):
    h,a=score(e)
    return (h,a) if e["home_id"]==team else (a,h)
def market(key,label, outcomes, price=None):
    """Outcomes: list[(id, label, p)], normalized per mutually exclusive outcome group."""
    total=sum(max(0,p) for _,_,p in outcomes)
    return {"id":key,"label":label,"outcomes":[{"id":i,"label":l,"p":round(max(0,p)/max(total,1e-12),6)} for i,l,p in outcomes],**({"line":price} if price is not None else {})}
def binary(key,label,yes,no,p,line=None): return market(key,label,[("yes",yes,p),("no",no,1-p)],line)
def weighted_stats(games,team,prior,shrink,n,venue=None):
    gs=games[-n:]
    # Recent form, exponentially decayed, empirical-Bayes shrinkage against league priors.
    w=[.88**(len(gs)-1-i) * (1.25 if venue and (e["home_id"]==team)==(venue=="home") else 1) for i,e in enumerate(gs)]
    gf=sum(v*goals_for(e,team)[0] for v,e in zip(w,gs))
    ga=sum(v*goals_for(e,team)[1] for v,e in zip(w,gs))
    return (gf+shrink*prior)/(sum(w)+shrink),(ga+shrink*prior)/(sum(w)+shrink)
def context(e, history, params):
    cutoff=(dt.datetime.fromisoformat(e["start"])-dt.timedelta(hours=6)).isoformat()
    hist=sorted((x for x in history if valid(x) and x["league"]==e["league"] and x["start"]<=cutoff),key=lambda x:x["start"])
    home=team_games(hist,e["home_id"]); away=team_games(hist,e["away_id"])
    if len(hist)<20 or min(len(home),len(away))<4: return None
    freshness=45 if e["sport"] in ("football","american-football") else 30
    latest=(dt.datetime.fromisoformat(e["start"])-dt.timedelta(days=freshness)).isoformat()
    if home[-1]["start"]<latest or away[-1]["start"]<latest:return None
    h_avg=avg([x["home_score"] for x in hist[-300:]],1.5)
    a_avg=avg([x["away_score"] for x in hist[-300:]],1.2)
    prior=max(.15,(h_avg+a_avg)/2)
    hs,hd=weighted_stats(home,e["home_id"],prior,params["shrink"],params["recent"],"home")
    aws,ad=weighted_stats(away,e["away_id"],prior,params["shrink"],params["recent"],"away")
    # Blend offense and opposition defense, use observed league home advantage.
    mu_h=(hs+ad)/2+(h_avg-a_avg)/2
    mu_a=(aws+hd)/2-(h_avg-a_avg)/2
    h2h=[x for x in home if e["away_id"] in (x["home_id"],x["away_id"])][-5:]
    if h2h:
        w=params["h2h"]*min(1,len(h2h)/3)
        hf=avg([goals_for(x,e["home_id"])[0] for x in h2h],mu_h)
        af=avg([goals_for(x,e["away_id"])[0] for x in h2h],mu_a)
        mu_h=mu_h*(1-w)+hf*w; mu_a=mu_a*(1-w)+af*w
    sport=e["sport"]
    bounds={"football":(.15,5.5),"basketball":(40,170),"hockey":(.25,8),"baseball":(.35,15),"american-football":(2,60)}
    lo,hi=bounds[sport]; mu_h=clip(mu_h,lo,hi); mu_a=clip(mu_a,lo,hi)
    margins=[x["home_score"]-x["away_score"] for x in hist[-300:]]
    totals=[x["home_score"]+x["away_score"] for x in hist[-300:]]
    return {"home_mu":mu_h,"away_mu":mu_a,"home_matches":len(home),"away_matches":len(away),
            "league_matches":len(hist),"h2h_count":len(h2h),"h2h":[{"date":x["start"][:10],"home":x["home"],"away":x["away"],"home_score":x["home_score"],"away_score":x["away_score"]} for x in h2h],
            "home_form":[{"opponent": x["away"] if x["home_id"]==e["home_id"] else x["home"],"for":goals_for(x,e["home_id"])[0],"against":goals_for(x,e["home_id"])[1]} for x in home[-5:]],
            "away_form":[{"opponent": x["away"] if x["home_id"]==e["away_id"] else x["home"],"for":goals_for(x,e["away_id"])[0],"against":goals_for(x,e["away_id"])[1]} for x in away[-5:]],
            "margin_sd":max(1,pstdev(margins)),"total_sd":max(1,pstdev(totals))}
def football_markets(c, full=True, power=1.0):
    # Last Poisson bucket is 15+; tails are tiny at clipped rates. Assign to 15 for bounded matrix.
    x=pmf(c["home_mu"],15); y=pmf(c["away_mu"],15)
    mat0=[(h,a,(p*q)**power) for h,p in enumerate(x) for a,q in enumerate(y)]
    mass=sum(p for h,a,p in mat0)
    mat=[(h,a,p/mass) for h,a,p in mat0]
    prob=lambda f: sum(p for h,a,p in mat if f(h,a))
    H=prob(lambda h,a:h>a); D=prob(lambda h,a:h==a); A=1-H-D
    result=[market("result","Full-time result",[("home","Home win",H),("draw","Draw",D),("away","Away win",A)]),
            binary("btts","Both teams to score","Yes","No",prob(lambda h,a:h>0 and a>0)),
            binary("total_2.5","Total goals 2.5","Over 2.5","Under 2.5",prob(lambda h,a:h+a>2.5),2.5)]
    if not full:return result
    for v,l in [(H+D,"Home or draw"),(A+D,"Away or draw"),(H+A,"Home or away")]:
        key={"Home or draw":"1X","Away or draw":"X2","Home or away":"12"}[l]
        result.append(binary("dc_"+key,"Double chance · "+key,l,"Not "+l,v))
    for line in (.5,1.5,3.5,4.5,5.5):
        result.append(binary("total_"+str(line),f"Total goals {line}",f"Over {line}",f"Under {line}",prob(lambda h,a:h+a>line),line))
    for side in ("home","away"):
        for line in (.5,1.5,2.5):
            result.append(binary(f"{side}_goals_{line}",f"{side.title()} goals {line}",f"Over {line}",f"Under {line}",prob(lambda h,a:(h if side=="home" else a)>line),line))
    for line in (-2.5,-1.5,-.5,.5,1.5,2.5):
        if line==-.5 or line==.5:continue
        result.append(binary("handicap_"+str(line),f"Home handicap {line:+g}",f"Home {line:+g}",f"Away {-line:+g}",prob(lambda h,a:h+line>a),line))
    result.append(market("result_btts","Result & both teams to score",[(s+"_"+b,s.title()+" / BTTS "+b,prob(lambda h,a,s=s,b=b:("home" if h>a else "away" if h<a else "draw")==s and ("yes" if min(h,a)>0 else "no")==b)) for s in ("home","draw","away") for b in ("yes","no")]))
    result.append(market("correct_score","Correct score",[(f"{h}-{a}",f"{h}–{a}",prob(lambda x,y,h=h,a=a:x==h and y==a)) for h in range(6) for a in range(6)]+[("other","All other scorelines",prob(lambda h,a:max(h,a)>5))]))
    return result
def other_markets(c,e,full=True,power=1.0):
    c={**c,"margin_sd":c["margin_sd"]/math.sqrt(power),"total_sd":c["total_sd"]/math.sqrt(power)}
    margin=c["home_mu"]-c["away_mu"]; total=c["home_mu"]+c["away_mu"]
    # Continuity-corrected normal approximation; no fake sportsbook lines.
    draw=max(0,cdf((.5-margin)/c["margin_sd"])-cdf((-.5-margin)/c["margin_sd"]))
    home=normal_over(.5,margin,c["margin_sd"]); away=1-home-draw
    if e["sport"]=="american-football":
        result=[market("result","Full-time result",[("home","Home win",home),("draw","Tie",draw),("away","Away win",away)])]
    else:
        p=home/(home+away) if home+away else .5
        result=[market("result","Game winner (incl. overtime)",[("home","Home win",p),("away","Away win",1-p)])]
    if not full:return result
    midpoint=math.floor(total)+.5
    lines=[midpoint]
    offsets={"basketball":(5,10),"hockey":(1,2),"baseball":(1,2),"american-football":(3,7)}[e["sport"]]
    lines=sorted({midpoint+d for d in (0,-offsets[0],offsets[0],-offsets[1],offsets[1]) if midpoint+d>0})
    for line in lines:result.append(binary("total_"+str(line),f"Projected total {line}",f"Over {line}",f"Under {line}",normal_over(line,total,c["total_sd"]),line))
    base=math.floor(-margin)+.5
    for line in sorted({base,base-offsets[0],base+offsets[0],base-offsets[1],base+offsets[1]}):
        result.append(binary("spread_"+str(line),f"Projected home spread {line:+g}",f"Home {line:+g}",f"Away {-line:+g}",normal_over(-line,margin,c["margin_sd"]),line))
    for side in ("home","away"):
        line=math.floor(c[side+"_mu"])+.5
        sd=math.sqrt(c["margin_sd"]**2+c["total_sd"]**2)/2
        result.append(binary(f"{side}_points_{line}",f"Projected {side} team total {line}",f"Over {line}",f"Under {line}",normal_over(line,c[side+"_mu"],sd),line))
    return result
def predict(e,history,params,full=True,power=1.0):
    c=context(e,history,params)
    if c is None:return None
    return c, football_markets(c,full,power) if e["sport"]=="football" else other_markets(c,e,full,power)
def actual(m,h,a):
    k=m["id"]; line=m.get("line")
    if k=="result":return "home" if h>a else "away" if h<a else "draw"
    if k=="btts":return "yes" if min(h,a)>0 else "no"
    if k.startswith("dc_"):return "yes" if ((k=="dc_1X" and h>=a) or (k=="dc_X2" and a>=h) or (k=="dc_12" and h!=a)) else "no"
    if k.startswith("total_"):return "yes" if h+a>line else "no"
    if k.startswith(("handicap_","spread_")):return "yes" if h+line>a else "no"
    if k.startswith(("home_goals_","home_points_")):return "yes" if h>line else "no"
    if k.startswith(("away_goals_","away_points_")):return "yes" if a>line else "no"
    if k=="correct_score":return f"{h}-{a}" if max(h,a)<=5 else "other"
    if k=="result_btts":return ("home" if h>a else "away" if h<a else "draw")+"_"+("yes" if min(h,a)>0 else "no")
    return None
def brier(m,y):
    if y not in [o["id"] for o in m["outcomes"]]:return None
    return sum((o["p"]-(1 if o["id"]==y else 0))**2 for o in m["outcomes"])/len(m["outcomes"])
def tune(history):
    """Walk-forward chronological validation. Select on calibration segment; report untouched test."""
    groups=defaultdict(list)
    for e in sorted((e for e in history if valid(e)),key=lambda e:e["start"]):groups[e["league"]].append(e)
    models={}; reports={}
    for league,items in groups.items():
        # Bound cost and maintain an untouched chronological validation portion.
        if len(items)<45:
            models[league]=PARAMS[0]; reports[league]={"model":"balanced","validation":0,"holdout":0,"brier":None};continue
        cutoff=max(25,int(len(items)*.78)); first=max(25,cutoff-160)
        # Ensure selection uses enough training, no future event may enter its own features.
        scores=[]
        for p in PARAMS:
            loss=[]
            for e in items[first:cutoff]:
                pred=predict(e,items,p,False)
                if pred:
                    for m in pred[1]:
                        v=brier(m,actual(m,*score(e)))
                        if v is not None:loss.append(v)
            scores.append((avg(loss,1),len(loss),p))
        loss,n,best=min(scores,key=lambda a:a[0]) if max(x[1] for x in scores)>=15 else (None,0,PARAMS[0])
        hold=[]; hit=[]
        for e in items[cutoff:][-200:]:
            pred=predict(e,items,best,False)
            if pred:
                for m in pred[1]:
                    y=actual(m,*score(e)); v=brier(m,y)
                    if v is None:continue
                    hold.append(v); hit.append(max(m["outcomes"],key=lambda o:o["p"])["id"]==y)
        models[league]=best;reports[league]={"model":best["name"],"validation":n,"holdout":len(hold),"brier":round(avg(hold,0),4) if hold else None,"accuracy":round(avg(hit,0),4) if hit else None}
    return models,reports

def feedback_calibration(ledger):
    """Learn a bounded distribution adjustment from actual locked forecasts, not fabricated feedback.
    Tune on an earlier segment, require improvement on a later holdout before using non-default power.
    Football recalibrates the score matrix jointly to preserve coherent overlapping markets.
    """
    sports=defaultdict(list)
    for r in ledger.values():
        if r.get("settled") and r.get("context"):sports[r["sport"]].append(r)
    result={}
    for sport,rows in sports.items():
        rows=sorted(rows,key=lambda r:r["forecast_at"])[-500:]
        if len(rows)<60:
            result[sport]={"power":1.0,"samples":len(rows),"holdout":0,"improved":False};continue
        cut=int(len(rows)*.75)
        def loss(part,power):
            values=[]
            for r in part:
                c=r["context"]; h=r["settled"]["home"];a=r["settled"]["away"]
                ms=football_markets(c,False,power) if sport=="football" else other_markets(c,r,False,power)
                for m in ms:
                    n=brier(m,actual(m,h,a))
                    if n is not None:values.append(n)
            return avg(values,1.0)
        baseline=loss(rows[cut:],1.0)
        chosen=min((.7,.85,1.0,1.15,1.3),key=lambda power:loss(rows[:cut],power))
        changed=loss(rows[cut:],chosen)
        improving=chosen!=1.0 and changed+0.002<baseline
        result[sport]={"power":chosen if improving else 1.0,"samples":len(rows),"holdout":len(rows)-cut,
                       "baseline_brier":round(baseline,4),"candidate_brier":round(changed,4),"improved":improving}
    return result
