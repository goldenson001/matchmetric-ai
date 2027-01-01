"""Offline as-of replay. Input: frozen real provider result archive; never uses API keys."""
import argparse, datetime as dt, gzip, hashlib, json, math, sys
from pathlib import Path
from collections import defaultdict, Counter
from concurrent.futures import ProcessPoolExecutor
from unittest.mock import patch
from zoneinfo import ZoneInfo
from engine import model as M, builder as B, run
from engine.evidence import summarize
from engine.identity import dedupe_finals, family, moment
TZ=ZoneInfo("Europe/Brussels")
H=dt.timedelta(hours=6)
def day(e):return moment(e["start"]).astimezone(TZ).date().isoformat()
def cutoff(d):return dt.datetime.fromisoformat(d).replace(tzinfo=TZ).astimezone(dt.timezone.utc)
def mean(xs):return sum(xs)/len(xs) if xs else None
def market_for(c,e,power=1,full=True):return M.football_markets(c,full,power) if e["sport"]=="football" else M.other_markets(c,e,full,power)
def loss(ms,e):return [M.brier(m,M.actual(m,*M.score(e))) for m in ms if M.actual(m,*M.score(e)) in {x["id"] for x in m["outcomes"]}]
def rowkey(e):return M.event_key(e)
def empirical(m,prior):
    ids=[x["id"] for x in m["outcomes"]]; counts=Counter(M.actual(m,*M.score(e)) for e in prior)
    return {k:(counts[k]+1)/(sum(counts[k] for k in ids)+len(ids)) for k in ids}
def score_market(m,e,prior):
    y=M.actual(m,*M.score(e)); p={o["id"]:o["p"] for o in m["outcomes"]}
    if y not in p:return None
    top=max(p,key=p.get); q=empirical(m,prior); base=max(q,key=q.get)
    bs=lambda v:sum((v[k]-(k==y))**2 for k in p)/len(p)
    return {"market":m["id"],"p":p[top],"hit":int(top==y),"brier":bs(p),"base_brier":bs(q),"base_hit":int(base==y),"logloss":-math.log(max(1e-12,p[y])),"base_logloss":-math.log(max(1e-12,q[y])),"outcome":top}
def groupmarket(k,s):
    if s=="football":return k
    if k.startswith("total_"):return "projected_total"
    if k.startswith("spread_"):return "projected_spread"
    if k.startswith(("home_points_","away_points_")):return "projected_team_total"
    return k
def league_work(arg):
    league,items=arg
    # Compute already-completed training forecasts at the engine's original
    # kickoff minus six-hour availability assumption, once per candidate.
    traincache={}
    for i,e in enumerate(items):
        if i<20:continue
        vals=[]
        for p in M.PARAMS:
            c=M.context(e,items[:i],p)
            vals.append((c,loss(market_for(c,e,full=False),e)) if c else (None,[]))
        traincache[rowkey(e)]=vals
    daily=defaultdict(list)
    for e in items:daily[day(e)].append(e)
    locked={};score_rows=[];combos=[];replay=[];model_counts=Counter();powers=Counter();no=0
    selected_cache={}
    for d,events in sorted(daily.items()):
        now=cutoff(d); prior=[e for e in items if moment(e["start"])<=now-H]
        tr,te=M.split_time(prior)
        fit,promotion=M.development_split(tr)
        losses=[]; ns=[]
        for j in range(len(M.PARAMS)):
            arr=[traincache.get(rowkey(e),[(None,[])]*len(M.PARAMS))[j][1] for e in fit]
            losses.append(mean([v for a in arr for v in a]) if any(arr) else 1)
            ns.append(sum(bool(a) for a in arr))
        j=min((j for j in range(len(M.PARAMS)) if ns[j]>=30 and losses[j]+.003<losses[0]),key=lambda j:losses[j],default=0)
        # Approve any model change on a second set, never the qualification set.
        if j:
            pairs=[]
            for e in promotion:
                entry=traincache.get(rowkey(e))
                if entry and entry[j][0] and entry[0][0]:
                    y=M.actual({"id":"result"},*M.score(e))
                    pairs.append((M.brier(market_for(entry[j][0],e,full=False)[0],y),M.brier(market_for(entry[0][0],e,full=False)[0],y)))
            if len(pairs)<30 or mean([a for a,b in pairs])+.002>=mean([b for a,b in pairs]):j=0
        def contexts(part):
            return [(traincache[rowkey(e)][j][0],e) for e in part if rowkey(e) in traincache and traincache[rowkey(e)][j][0]]
        power,_=M.select_power(contexts(fit),contexts(promotion))
        # Reproduce historical evidence counts from the untouched qualification set.
        validation={"validation_protocol":"three-way-purged-v1","calibration_power":power,"holdout_events":0,"markets":{},"builder_markets":{}}
        evidence=defaultdict(list); b_evidence=defaultdict(list); ce=defaultdict(list); bc=defaultdict(list)
        for e in te:
            k=rowkey(e); entry=traincache.get(k)
            if not entry or not entry[j][0] or not entry[0][0]:continue
            validation["holdout_events"]+=1
            if (k,j,power) not in selected_cache:
                c=entry[j][0]
                ms=market_for(c,e,power)
                selected_cache[k,j,power]=(ms,B.probabilities(c,power) if e["sport"]=="football" else {})
            ms,ps=selected_cache[k,j,power]
            for m in ms:
                if m["id"] not in {"result","btts","total_2.5","dc_1X","dc_X2","dc_12","total_1.5","total_3.5"}:continue
                v=M.brier(m,M.actual(m,*M.score(e)))
                if v is not None:
                    evidence[m["id"]].append(v);o=max(m["outcomes"],key=lambda x:x["p"]);ce[m["id"]].append((o["id"],o["p"],o["id"]==M.actual(m,*M.score(e))))
            for k,p in ps.items():
                y=int(B.matches(B.TEMPLATES[k],*M.score(e)));b_evidence[k].append(y);bc[k].append(("yes",p,y))
        validation["markets"]={k:{"n":len(x),"confidence_bins":summarize(ce[k])} for k,x in evidence.items()}
        validation["builder_markets"]={k:{"n":len(x),"observed":mean(x),"confidence_bins":summarize(bc[k])} for k,x in b_evidence.items()}
        for e in events:
            if moment(e["start"])<=now: no+=1;continue
            c=M.context(e,prior,M.PARAMS[j],as_of=now.isoformat()); fixed=M.context(e,prior,M.PARAMS[0],as_of=now.isoformat())
            if c is None or fixed is None:no+=1;continue
            model_counts[M.PARAMS[j]["name"]]+=1;powers[str(power)]+=1
            ms=market_for(c,e,power)
            comparison=market_for(fixed,e,1,False)
            uncal=market_for(c,e,1,False)
            main=next(m for m in ms if m["id"]=="result")
            fixed_m=comparison[0];uncal_m=uncal[0];base=prior[-300:]
            for m in ms:
                r=score_market(m,e,base)
                if r:
                    r.update({"league":league,"sport":e["sport"],"group":groupmarket(m["id"],e["sport"]),"day":d})
                    if m["id"]=="result":
                        r.update({"fixed_brier":M.brier(fixed_m,M.actual(fixed_m,*M.score(e))),"uncal_brier":M.brier(uncal_m,M.actual(uncal_m,*M.score(e))),"fixed_hit":int(max(fixed_m["outcomes"],key=lambda x:x["p"])["id"]==M.actual(fixed_m,*M.score(e))),"uncal_hit":int(max(uncal_m["outcomes"],key=lambda x:x["p"])["id"]==M.actual(uncal_m,*M.score(e)))})
                    score_rows.append(r)
            pr=B.build_forecast(c,power,validation,now.isoformat(),M.PARAMS[j]["name"],M.VERSION) if e["sport"]=="football" else None
            if pr:
                for x in pr["combinations"]:
                    p=x["p"]; y=int(B.matches(x["components"],*M.score(e)))
                    q=(sum(B.matches(x["components"],*M.score(z)) for z in base)+1)/(len(base)+2)
                    combos.append({"league":league,"id":x["id"],"p":p,"y":y,"base_p":q,"day":d})
            k=rowkey(e)
            r={**e,"key":k,"forecast_at":now.isoformat(),"context":c,"markets":ms,"validation":validation,"news_flag":False,"calibration_power":power,"quote":None,"builder":pr}
            replay.append(r)
            locked[k]={**r,"context":{**c,**{v:round(c[v],2) for v in ("home_mu","away_mu","margin_sd","total_sd")}},"settled":{"home":e["home_score"],"away":e["away_score"]}}
    print(f"{league}: {len(items)} input, {len(replay)} forecast",file=sys.stderr,flush=True)
    return (replay,score_rows,combos,dict(model_counts),dict(powers),no)
def wilson(k,n):
    if not n:return None
    p=k/n;z=1.96;den=1+z*z/n;c=(p+z*z/(2*n))/den;w=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return [max(0,c-w),min(1,c+w)]
def stats(rs):
    n=len(rs)
    if not n:return {"n":0}
    out={k:mean([r[k] for r in rs]) for k in ("p","hit","brier","base_brier","base_hit","logloss","base_logloss")}
    out.update({"n":n,"wins":sum(r["hit"] for r in rs),"wilson95":wilson(sum(r["hit"] for r in rs),n)})
    for k in ("fixed_brier","uncal_brier","fixed_hit","uncal_hit"):
        if all(k in r for r in rs):out[k]=mean([r[k] for r in rs])
    return out
def combostats(rs):
    n=len(rs);return {"n":n,"wins":sum(r["y"] for r in rs),"observed":mean([r["y"] for r in rs]),"mean_probability":mean([r["p"] for r in rs]),"brier":mean([(r["p"]-r["y"])**2 for r in rs]),"base_brier":mean([(r["base_p"]-r["y"])**2 for r in rs]),"wilson95":wilson(sum(r["y"] for r in rs),n)}
def grouped(rows,func,summary):
    d=defaultdict(list)
    for r in rows:d[func(r)].append(r)
    return {str(k):summary(v) for k,v in sorted(d.items())}
def main():
    ap=argparse.ArgumentParser();ap.add_argument("history");ap.add_argument("output");ap.add_argument("--workers",type=int,default=5);a=ap.parse_args()
    raw=gzip.open(a.history,"rt");raw=json.load(raw);hist,integrity=dedupe_finals(raw);hist=[e for e in hist if M.valid(e)]
    groups=defaultdict(list)
    for e in hist:groups[family(e["league"])].append(e)
    with ProcessPoolExecutor(max_workers=a.workers) as pool:res=list(pool.map(league_work,groups.items()))
    rows=[r for x in res for r in x[0]];scores=[r for x in res for r in x[1]];combos=[r for x in res for r in x[2]]
    result=[r for r in scores if r["market"]=="result"]
    byday=defaultdict(list)
    for r in rows:byday[day(r)].append(r)
    tickets={}; bykey={r["key"]:r for r in rows}
    for d,rs in sorted(byday.items()):
        now=cutoff(d).isoformat();keys={r["key"] for r in rs}
        with patch.object(run,"now_iso",return_value=now):run.make_parlays(rs,d,tickets,keys)
        B.select_tickets(rs,d,tickets,keys,now)
        B.select_btts_win(rs,d,tickets,keys,now)
    ticket_rows=[]; legs=[]
    for k,t in tickets.items():
        ys=[]
        for l in t["legs"]:
            r=bykey[l["event_key"]]
            if l["market_id"]=="builder":y=B.matches(B.TEMPLATES[l["outcome_id"]],*M.score(r))
            else:
                m=next(m for m in r["markets"] if m["id"]==l["market_id"]);y=M.actual(m,*M.score(r))==l["outcome_id"]
            ys.append(y);legs.append({"kind":t.get("kind","standard"),"tier":t["tier"],"p":l["p"],"y":int(y)})
        t["status"]="won" if all(ys) else "lost"
        p=t["joint_estimate"]; ticket_rows.append({"kind":t.get("kind","standard"),"tier":t["tier"],"date":t["date"],"p":p,"y":int(all(ys)),"base_p":0,"nlegs":len(ys),"legs":len(ys),"key":k})
    def ticketstats(rs):
        d=combostats(rs);d.pop("base_brier");d["mean_legs"]=mean([x["nlegs"] for x in rs]);return d
    def legstats(rs):
        n=len(rs);return {"n":n,"wins":sum(r["y"] for r in rs),"observed":mean([r["y"] for r in rs]),"mean_probability":mean([r["p"] for r in rs])}
    mc=Counter();pc=Counter()
    for x in res:mc.update(x[3]);pc.update(x[4])
    report={"input_sha256":hashlib.sha256(Path(a.history).read_bytes()).hexdigest(),"version":M.VERSION,"validation_protocol":"three-way-purged-v1","standard_ticket_policy":run.tickets.STANDARD_POLICY_VERSION,"standard_thresholds":run.tickets.POLICIES["standard"],"raw":len(raw),"unique_valid":len(hist),"integrity":integrity,"start":hist[0]["start"],"end":hist[-1]["start"],"matches_forecast":len(rows),"no_forecast":len(hist)-len(rows),"forecast_days":len(byday),"input_leagues":{k:len(v) for k,v in groups.items()},"model_counts":dict(mc),"calibration_powers":dict(pc),"results":stats(result),"results_by_league":grouped(result,lambda r:r["league"],stats),"results_by_sport":grouped(result,lambda r:r["sport"],stats),"result_calibration":grouped(result,lambda r:min(int(r["p"]*10),9),stats),"market_count":len(scores),"markets":grouped(scores,lambda r:r["sport"]+":"+r["group"],stats),"market_calibration":grouped(scores,lambda r:min(int(r["p"]*10),9),stats),"builder_count":len(combos),"builder_templates":grouped(combos,lambda r:r["id"],combostats),"builder_calibration":grouped(combos,lambda r:min(int(r["p"]*10),9),combostats),"ticket_counts":len(tickets),"daily_portfolio":run.tickets.portfolio(tickets.values()),"tickets":grouped(ticket_rows,lambda r:r["kind"]+":"+r["tier"],ticketstats),"ticket_legs":grouped(legs,lambda r:r["kind"]+":"+r["tier"],legstats),"ticket_rows":ticket_rows,"notes":["Result-only historical archive; daily midnight Europe/Brussels forecasts; six hour assumed result availability; no historical news, odds, injuries, cancellation or fixture-list snapshots. Not ROI, live prospective accuracy, or a full historical market replay.","Replay uses final observed fixture list, assumes known at forecast time; historical validation approximates production model using fit/promotion/qualification purged splits and training score thresholds; production additionally checks external research evidence; no retrospective selection of final replay outputs."] }
    Path(a.output).write_text(json.dumps(report,indent=2));print(json.dumps({k:report[k] for k in ("raw","unique_valid","matches_forecast","forecast_days","results","ticket_counts","tickets")},indent=2))
if __name__=="__main__":main()
