"""Deterministic, time-ordered sports forecasting. No external model dependency."""
import math
import datetime as dt
from collections import defaultdict
from statistics import mean, pstdev
from .identity import family, team, moment
from .evidence import summarize

VERSION = "1.4.0"
PARAMS = [
    {"name": "balanced", "shrink": 6, "recent": 12, "h2h": .08},
    {"name": "recent", "shrink": 4, "recent": 7, "h2h": .06},
    {"name": "conservative", "shrink": 12, "recent": 18, "h2h": .03},
    {"name": "h2h-aware", "shrink": 8, "recent": 14, "h2h": .18},
    {"name": "opponent-adjusted", "shrink": 6, "recent": 18, "h2h": .04, "rating": True},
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
    return (e.get("status")=="final" and type(h) is int and type(a) is int and min(h,a)>=0
            and e.get("home_id")!=e.get("away_id") and (h!=a or e.get("sport") in ("football","american-football")))
def team_games(events, team):
    return [e for e in events if team in (e["_home_team"],e["_away_team"])]
def goals_for(e, team):
    h,a=score(e)
    return (h,a) if e["_home_team"]==team else (a,h)
def market(key,label, outcomes, price=None):
    """Outcomes: list[(id, label, p)], normalized per mutually exclusive outcome group."""
    total=sum(max(0,p) for _,_,p in outcomes)
    return {"id":key,"label":label,"outcomes":[{"id":i,"label":l,"p":round(max(0,p)/max(total,1e-12),6)} for i,l,p in outcomes],**({"line":price} if price is not None else {})}
def binary(key,label,yes,no,p,line=None): return market(key,label,[("yes",yes,p),("no",no,1-p)],line)
def weighted_stats(games,team,prior,shrink,n,venue=None):
    gs=games[-n:]
    # Recent form, exponentially decayed, empirical-Bayes shrinkage against league priors.
    w=[.88**(len(gs)-1-i) * (1.25 if venue and (e["_home_team"]==team)==(venue=="home") else 1) for i,e in enumerate(gs)]
    gf=sum(v*goals_for(e,team)[0] for v,e in zip(w,gs))
    ga=sum(v*goals_for(e,team)[1] for v,e in zip(w,gs))
    return (gf+shrink*prior)/(sum(w)+shrink),(ga+shrink*prior)/(sum(w)+shrink)
def opponent_adjusted(hist,hteam,ateam,havg,aavg,shrink,neutral):
    """Ridge-shrunk alternating attack and defensive ratings over recent league results."""
    obs=[]
    for i,x in enumerate(hist[-700:]):
        weight=.998**(min(len(hist),700)-1-i)
        h,a=x["_home_team"],x["_away_team"]
        hb,ab=(havg+aavg)/2,(havg+aavg)/2
        if not x.get("neutral"):hb,ab=havg,aavg
        obs.extend([(h,a,x["home_score"]-hb,weight),(a,h,x["away_score"]-ab,weight)])
    attack=defaultdict(float); defense=defaultdict(float)
    for _ in range(4):
        sums=defaultdict(float);weights=defaultdict(float)
        for t,o,y,w in obs:sums[t]+=w*(y-defense[o]);weights[t]+=w
        attack=defaultdict(float,{t:sums[t]/(weights[t]+shrink) for t in sums})
        sums=defaultdict(float);weights=defaultdict(float)
        for t,o,y,w in obs:sums[o]+=w*(y-attack[t]);weights[o]+=w
        defense=defaultdict(float,{t:sums[t]/(weights[t]+shrink) for t in sums})
    if neutral:havg=aavg=(havg+aavg)/2
    return havg+attack[hteam]+defense[ateam],aavg+attack[ateam]+defense[hteam]
def model_team(e,side):
    # College sources share ESPN's positive numeric team IDs. Names can change,
    # and identical names can belong to distinct colleges.
    if e.get("league") in ("mens-college-basketball","womens-college-basketball"):
        value=str(e.get(side+"_id",""))
        if value.isdigit() and int(value)>0:return "espn:"+value
    return team(e,side)
def display_form(e,history,as_of):
    """Available same-league scores before the edition cutoff, even if a
    fixture has insufficient data for a model forecast."""
    cutoff=min(moment(e["start"]),moment(as_of))-dt.timedelta(hours=6)
    hist=sorted((x for x in history if valid(x) and family(x["league"])==family(e["league"]) and moment(x["start"])<=cutoff),key=lambda x:x["start"])
    # NBA/NHL/football/college teams cannot play the same opponent twice on
    # a UTC date in the relevant schedule. Cross-feed kickoff offsets may
    # defeat timestamp dedupe, so reject conflicting daily observations.
    if e["sport"]!="baseball":
        groups={}
        for x in hist:
            key=(x["start"][:10],*sorted((model_team(x,"home"),model_team(x,"away"))))
            groups.setdefault(key,[]).append(x)
        # Reversed venue is itself conflicting evidence, not a second result.
        hist=sorted((v[-1] for v in groups.values() if len({(model_team(x,"home"),x["home_score"],x["away_score"]) for x in v})==1),key=lambda x:x["start"])
    h,a=model_team(e,"home"),model_team(e,"away")
    def form(t):
        result=[]
        for x in hist:
            hs,ats=model_team(x,"home"),model_team(x,"away")
            if t==hs:result.append({"date":x["start"][:10],"opponent":x["away"],"for":x["home_score"],"against":x["away_score"],"source":x.get("source"),"source_url":x.get("source_url")})
            elif t==ats:result.append({"date":x["start"][:10],"opponent":x["home"],"for":x["away_score"],"against":x["home_score"],"source":x.get("source"),"source_url":x.get("source_url")})
        return result[-5:]
    h2h=[{"date":x["start"][:10],"home":x["home"],"away":x["away"],"home_score":x["home_score"],"away_score":x["away_score"],"source":x.get("source"),"source_url":x.get("source_url")} for x in hist if {model_team(x,"home"),model_team(x,"away")}=={h,a}]
    return {"home_form":form(h),"away_form":form(a),"h2h":h2h[-5:],"h2h_all":h2h}
def context(e, history, params, as_of=None):
    kickoff=moment(e["start"])
    cutoff=min(kickoff,moment(as_of) if as_of else kickoff)-dt.timedelta(hours=6)
    # Backtests assume scores become available six hours after kickoff; live use
    # only already retrieved finals and the forecast's actual timestamp.
    hist=sorted(({**x,"_home_team":model_team(x,"home"),"_away_team":model_team(x,"away")} for x in history if valid(x)
                  and family(x["league"])==family(e["league"]) and moment(x["start"])<=cutoff),key=lambda x:x["start"])
    hteam,ateam=model_team(e,"home"),model_team(e,"away")
    home=team_games(hist,hteam); away=team_games(hist,ateam)
    if len(hist)<20 or min(len(home),len(away))<4: return None
    freshness=45 if e["sport"] in ("football","american-football") else 30
    latest=(kickoff-dt.timedelta(days=freshness)).isoformat()
    if home[-1]["start"]<latest or away[-1]["start"]<latest:return None
    h_avg=avg([x["home_score"] for x in hist[-300:]],1.5)
    a_avg=avg([x["away_score"] for x in hist[-300:]],1.2)
    prior=max(.15,(h_avg+a_avg)/2)
    hs,hd=weighted_stats(home,hteam,prior,params["shrink"],params["recent"],"home")
    aws,ad=weighted_stats(away,ateam,prior,params["shrink"],params["recent"],"away")
    # Blend offense and opposition defense, use observed league home advantage.
    mu_h=(hs+ad)/2+(h_avg-a_avg)/2
    mu_a=(aws+hd)/2-(h_avg-a_avg)/2
    if params.get("rating"):
        mu_h,mu_a=opponent_adjusted(hist,hteam,ateam,h_avg,a_avg,params["shrink"],e.get("neutral") is True)
    elif e.get("neutral") is True:
        mu_h-=(h_avg-a_avg)/2;mu_a+=(h_avg-a_avg)/2
    h2h=[x for x in home if ateam in (x["_home_team"],x["_away_team"])][-5:]
    if h2h:
        w=params["h2h"]*min(1,len(h2h)/3)
        hf=avg([goals_for(x,hteam)[0] for x in h2h],mu_h)
        af=avg([goals_for(x,ateam)[0] for x in h2h],mu_a)
        mu_h=mu_h*(1-w)+hf*w; mu_a=mu_a*(1-w)+af*w
    sport=e["sport"]
    bounds={"football":(.15,5.5),"basketball":(40,170),"hockey":(.25,8),"baseball":(.35,15),"american-football":(2,60)}
    lo,hi=bounds[sport]; mu_h=clip(mu_h,lo,hi); mu_a=clip(mu_a,lo,hi)
    margins=[x["home_score"]-x["away_score"] for x in hist[-300:]]
    totals=[x["home_score"]+x["away_score"] for x in hist[-300:]]
    return {"home_mu":mu_h,"away_mu":mu_a,"home_matches":len(home),"away_matches":len(away),
            "league_matches":len(hist),"h2h_count":len(h2h),"h2h":[{"date":x["start"][:10],"home":x["home"],"away":x["away"],"home_score":x["home_score"],"away_score":x["away_score"]} for x in h2h],
            "home_form":[{"date":x["start"][:10],"opponent": x["away"] if x["_home_team"]==hteam else x["home"],"for":goals_for(x,hteam)[0],"against":goals_for(x,hteam)[1]} for x in home[-5:]],
            "away_form":[{"date":x["start"][:10],"opponent": x["away"] if x["_home_team"]==ateam else x["home"],"for":goals_for(x,ateam)[0],"against":goals_for(x,ateam)[1]} for x in away[-5:]],
            "margin_sd":max(1,pstdev(margins)),"total_sd":max(1,pstdev(totals))}
def football_score_matrix(c,power=1.0):
    # Last Poisson bucket is 15+; tails are tiny at clipped rates. Assign to 15 for bounded matrix.
    x=pmf(c["home_mu"],15); y=pmf(c["away_mu"],15)
    mat0=[(h,a,(p*q)**power) for h,p in enumerate(x) for a,q in enumerate(y)]
    mass=sum(p for h,a,p in mat0)
    return [(h,a,p/mass) for h,a,p in mat0]

def football_markets(c, full=True, power=1.0):
    mat=football_score_matrix(c,power)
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
    if full=="tickets":return result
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
    def spread_over(line):
        q=normal_over(-line,margin,c["margin_sd"])
        if e["sport"]=="american-football":return q
        # Winner market conditions on non-ties. The same distribution must be
        # used for any spread, excluding the zero-margin mass.
        return clip((q-(draw if line>.0 else 0))/(1-draw),0,1)
    midpoint=math.floor(total)+.5
    lines=[midpoint]
    offsets={"basketball":(5,10),"hockey":(1,2),"baseball":(1,2),"american-football":(3,7)}[e["sport"]]
    lines=sorted({midpoint+d for d in (0,-offsets[0],offsets[0],-offsets[1],offsets[1]) if midpoint+d>0})
    for line in lines:result.append(binary("total_"+str(line),f"Projected total {line}",f"Over {line}",f"Under {line}",normal_over(line,total,c["total_sd"]),line))
    base=math.floor(-margin)+.5
    for line in sorted({base,base-offsets[0],base+offsets[0],base-offsets[1],base+offsets[1]}):
        result.append(binary("spread_"+str(line),f"Projected home spread {line:+g}",f"Home {line:+g}",f"Away {-line:+g}",spread_over(line),line))
    for side in ("home","away"):
        line=math.floor(c[side+"_mu"])+.5
        sd=math.sqrt(c["margin_sd"]**2+c["total_sd"]**2)/2
        result.append(binary(f"{side}_points_{line}",f"Projected {side} team total {line}",f"Over {line}",f"Under {line}",normal_over(line,c[side+"_mu"],sd),line))
    return result
def predict(e,history,params,full=True,power=1.0,as_of=None):
    c=context(e,history,params,as_of)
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
def split_time(items,ratio=.78,gap_hours=6):
    """Partition by kickoff timestamp, purge boundary and group simultaneous fixtures."""
    if len(items)<45:return [],[]
    split=moment(items[int(len(items)*ratio)]["start"])
    train=[x for x in items if moment(x["start"])<=split-dt.timedelta(hours=gap_hours)]
    test=[x for x in items if moment(x["start"])>=split]
    return train[-160:],test[-200:]

def development_split(training):
    """Reserve independent model-promotion results inside development; never
    use the final qualification holdout to select parameters or temperature."""
    if len(training)<90:return training,[]
    boundary=moment(training[int(len(training)*.65)]["start"])
    fit=[e for e in training if moment(e["start"])<=boundary-dt.timedelta(hours=6)]
    promotion=[e for e in training if moment(e["start"])>=boundary]
    return (fit,promotion) if len(fit)>=40 and len(promotion)>=30 else (training,[])

def select_power(fit,promotion):
    """Fit a coherent distribution temperature on past scores, independently
    confirm on promotion scores; qualification is a third untouched set."""
    if len(fit)<40 or len(promotion)<30:return 1.0,{"status":"insufficient_development","fit":len(fit),"promotion":len(promotion)}
    def loss(rows,power):
        vals=[]
        for c,e in rows:
            ms=football_markets(c,False,power) if e["sport"]=="football" else other_markets(c,e,False,power)
            vals.extend(brier(m,actual(m,*score(e))) for m in ms if actual(m,*score(e)) in {o["id"] for o in m["outcomes"]})
        return avg(vals,1.0)
    baseline=loss(fit,1.0)
    chosen=min((.35,.5,.7,.85,1.0,1.15,1.3,1.5),key=lambda p:loss(fit,p)+.002*abs(p-1))
    before=loss(promotion,1.0);after=loss(promotion,chosen)
    accepted=chosen!=1.0 and loss(fit,chosen)+.002<baseline and after+.002<before
    return chosen if accepted else 1.0,{"status":"accepted" if accepted else "baseline_retained","candidate":chosen,"fit":len(fit),"promotion":len(promotion),"promotion_baseline_brier":round(before,6),"promotion_candidate_brier":round(after,6)}

def tune(history,research=None,multisport=None,euro_odds=None):
    research={x["canonical_league"]:x for x in (research or {}).get("competitions",[])} if (research or {}).get("engine_version")==VERSION else {}
    other=(multisport or {}).get("leagues",{}) if (multisport or {}).get("model_version")==VERSION else {}
    raw_euro=(euro_odds or {}).get("leagues",{}) if (euro_odds or {}).get("status")=="verified" and (euro_odds or {}).get("model_version")==VERSION else {}
    euro={}
    for k,v in raw_euro.items():
        try:
            age=(dt.datetime.now(dt.timezone.utc).date()-dt.date.fromisoformat(v["test_last_date"])).days
            if 2<=age<=730:euro[k]=v
        except (KeyError,ValueError,TypeError):continue
    groups=defaultdict(list)
    for e in sorted((e for e in history if valid(e)),key=lambda e:(e["start"],event_key(e))):groups[family(e["league"])].append(e)
    models={};reports={}
    for league,items in groups.items():
        training,holdout=split_time(items)
        fit,promotion=development_split(training)
        scores=[]
        for p in PARAMS:
            loss=[]; event_count=0
            for e in fit:
                pred=predict(e,items,p,False)
                if pred:
                    event_count+=1
                    for m in pred[1]:
                        v=brier(m,actual(m,*score(e)))
                        if v is not None:loss.append(v)
            scores.append((avg(loss,1),len(loss),p,event_count))
        base=scores[0]
        best=min([v for v in scores if v[3]>=30 and v[0]+.003<base[0]],key=lambda v:v[0],default=base)
        candidate=best[2]["name"]; gate="baseline"
        if best[2]!=PARAMS[0]:
            paired=[]
            for e in promotion:
                new=predict(e,items,best[2],False);old=predict(e,items,PARAMS[0],False)
                if new and old:
                    y=actual(new[1][0],*score(e))
                    paired.append((brier(new[1][0],y),brier(old[1][0],y)))
            external=research.get(league)
            passed=len(paired)>=30 and avg([x[0] for x in paired],1)+.002<avg([x[1] for x in paired],0)
            alt=euro.get(league,{})
            # For the predeclared opponent-adjusted candidate use the more
            # recent 2025/26 matched European odds test when it has >=200
            # matches. Choose the source by coverage before checking its score.
            if candidate=="opponent-adjusted" and alt.get("n",0)>=200:
                confirmed=alt.get("candidate")==candidate and alt.get("candidate_brier",1)+.002<alt.get("balanced_brier",0)
                if not confirmed:passed=False;gate="euro_research_not_confirmed"
                else:gate="accepted_euro_confirmed" if passed else "holdout_not_improved"
            elif external and (not external.get("research_gate_passed") or external.get("candidate")!=candidate):
                passed=False;gate="research_not_confirmed"
            else:gate="accepted" if passed else "holdout_not_improved"
            if not passed:best=base
        loss,n,params,training_events=best
        def contexts(part):
            return [(c,e) for e in part if (c:=context(e,items,params)) is not None]
        power,power_report=select_power(contexts(fit),contexts(promotion))
        hold=[]; hit=[]; by_market=defaultdict(list); confidence=defaultdict(list); baseline=[];groups_count=0; builder_validation=defaultdict(list)
        from .builder import probabilities, TEMPLATES, matches as combo_matches
        for e in holdout:
            pred=predict(e,items,params,False,power); old=predict(e,items,PARAMS[0],False)
            if not pred or not old:continue
            groups_count+=1
            for m,base in zip(pred[1],old[1]):
                y=actual(m,*score(e));v=brier(m,y);bv=brier(base,y)
                if v is None or bv is None:continue
                hold.append(v);baseline.append(bv)
                top=max(m["outcomes"],key=lambda o:o["p"]); ok=top["id"]==y; hit.append(ok)
                by_market[m["id"]].append((v,ok,top["p"]));confidence[m["id"]].append((top["id"],top["p"],ok))
            if e["sport"]=="football":
                for k,p in probabilities(pred[0],power).items():
                    y=combo_matches(TEMPLATES[k],*score(e));builder_validation[k].append((p,y))
            full=predict(e,items,params,True,power)
            if full:
                for m in full[1]:
                    if m["id"] not in {"dc_1X","dc_X2","dc_12","total_1.5","total_3.5"}:continue
                    y=actual(m,*score(e));v=brier(m,y)
                    if v is not None:
                        top=max(m["outcomes"],key=lambda o:o["p"]);by_market[m["id"]].append((v,top["id"]==y,top["p"]));confidence[m["id"]].append((top["id"],top["p"],top["id"]==y))
        market_reports={k:{"n":len(vals),"brier":round(avg([x[0] for x in vals],0),4),
                            "accuracy":round(avg([x[1] for x in vals],0),4),
                            "mean_confidence":round(avg([x[2] for x in vals],0),4),"confidence_bins":summarize(confidence[k])} for k,vals in by_market.items()}
        report={"validation_protocol":"three-way-purged-v1","calibration_power":power,"temperature_validation":power_report,"promotion_events":len(promotion),"promotion_end":promotion[-1]["start"] if promotion else None,"model":params["name"],"candidate":candidate,"promotion_gate":gate,"validation":n,"training_events":training_events,"holdout":len(hold),"holdout_events":groups_count,
                "brier":round(avg(hold,0),4) if hold else None,"baseline_brier":round(avg(baseline,0),4) if baseline else None,
                "accuracy":round(avg(hit,0),4) if hit else None,"markets":market_reports,
                "builder_markets":{k:{"n":len(v),"brier":round(avg([(p-y)**2 for p,y in v],0),4),
                "observed":round(avg([y for p,y in v],0),4),"mean_probability":round(avg([p for p,y in v],0),4),"confidence_bins":summarize([("yes",p,y) for p,y in v])} for k,v in builder_validation.items()},
                "validation_end":fit[-1]["start"] if fit else None,"holdout_start":holdout[0]["start"] if holdout else None}
        # Only same league, same exact model and recent completed test season.
        # This is separate evidence, not merged results or inflated live sample counts.
        ext=research.get(league,{}) or other.get(league,{})
        try:
            age=(dt.datetime.now(dt.timezone.utc).date()-dt.date.fromisoformat(ext["test_last_date"])).days
            if 2<=age<=730 and power==1.0:
                extra=ext.get("ticket_evidence",{}).get(params["name"],{})
                for kind in ("markets","builder_markets"):
                    for k,v in extra.get(kind,{}).items():
                        slot=report[kind].setdefault(k,{"n":0})
                        slot["historical_confidence_bins"]=v
                        slot["historical_source"]=("OpenFootball" if league in research else league.upper()+" historical score research")+" "+str(ext["test_season"])+" · "+params["name"]
        except (ValueError,TypeError,KeyError):pass
        alt=euro.get(league,{})
        # Select evidence per exact outcome/bin by sample size, not observed win
        # rate; never sum potentially overlapping sources. Prefer local rolling
        # evidence in qualify() whenever it has the required sample.
        external=alt.get("ticket_evidence",{}).get(params["name"],{}) if power==1.0 else {}
        if power==1.0 and not external and alt.get("candidate")==params["name"]:
            external={"builder_markets":alt.get("combinations",{})}
        for kind in ("markets","builder_markets"):
            for k,v in external.get(kind,{}).items():
                if v.get("n",0)<100:continue
                slot=report[kind].setdefault(k,{"n":0})
                bins=dict(slot.get("historical_confidence_bins",{}))
                sources={b:slot.get("historical_source","historical_research") for b in bins}
                for b,value in v.get("bins",{}).items():
                    if value.get("n",0)>bins.get(b,{}).get("n",0):
                        bins[b]=value
                        sources[b]="European Soccer Database 2025/26 · "+params["name"]
                if bins:
                    slot["historical_confidence_bins"]=bins
                    slot["historical_bin_sources"]=sources
                    slot.setdefault("historical_source","European Soccer Database 2025/26 · "+params["name"])
        models[league]=params;reports[league]=report
        for alias in {x["league"] for x in items}:models[alias]=params;reports[alias]=report
    return models,reports

def feedback_calibration(ledger):
    """Learn a bounded distribution adjustment from actual locked forecasts, not fabricated feedback.
    Select using earlier data only; separately report the later holdout without tuning on it.
    Football recalibrates the score matrix jointly to preserve coherent overlapping markets.
    """
    sports=defaultdict(list)
    for r in ledger.values():
        if r.get("settled") and r.get("context"):sports[family(r["league"])].append(r)
    result={}
    for league,rows in sports.items():
        sport=rows[0]["sport"]
        rows=sorted(rows,key=lambda r:r["start"])[-500:]
        if len(rows)<60:
            result[league]={"power":1.0,"samples":len(rows),"holdout":0,"improved":False};continue
        boundary=moment(rows[int(len(rows)*.75)]["start"])
        train=[r for r in rows if moment(r["start"])<=boundary-dt.timedelta(hours=6)]
        test=[r for r in rows if moment(r["start"])>=boundary]
        if len(train)<40 or len(test)<12:
            result[league]={"power":1.0,"samples":len(rows),"holdout":0,"improved":False};continue
        def loss(part,power):
            values=[]
            for r in part:
                c=r["context"]; h=r["settled"]["home"];a=r["settled"]["away"]
                ms=football_markets(c,False,power) if sport=="football" else other_markets(c,r,False,power)
                for m in ms:
                    n=brier(m,actual(m,h,a))
                    if n is not None:values.append(n)
            return avg(values,1.0)
        baseline=loss(test,1.0)
        chosen=min((.7,.85,1.0,1.15,1.3),key=lambda power:loss(train,power)+.002*abs(power-1))
        improving=chosen!=1.0 and loss(train,chosen)+0.002<loss(train,1.0)
        changed=loss(test,chosen if improving else 1.0)
        accepted=improving and len(test)>=20 and changed+.002<baseline
        result[league]={"power":chosen if accepted else 1.0,"samples":len(rows),"holdout":len(test),
                       "baseline_brier":round(baseline,4),"candidate_brier":round(changed,4),"improved":accepted,"holdout_improved":changed<baseline}
    return result
