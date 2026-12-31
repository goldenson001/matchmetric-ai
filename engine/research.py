"""Chronological research replay of permitted, date-precision historical results.
Does not alter public forecasts or represent archived scores as live fixture observations.
"""
import argparse, datetime as dt, hashlib, json, math
from collections import defaultdict, Counter
from pathlib import Path
from statistics import mean
from zoneinfo import ZoneInfo
from unittest.mock import patch
from .evidence import summarize
from . import archive, historical as H, model as M, builder as B, run, tickets
UTC=dt.timezone.utc
REPORT=H.ROOT/"site"/"data"/"research.json"
def anchor(d):return dt.datetime.fromisoformat(d).replace(tzinfo=UTC)
def to_event(x,l,season):
    # Internal day anchor only, not a purported kickoff. Forecast precedes the
    # calendar day; two calendar days of delay exclude ambiguous same-day finals.
    league,label,_=H.LEAGUES[l];key=hashlib.sha256((l+"|"+x["match_date"]+"|"+x["home"]+"|"+x["away"]).encode()).hexdigest()[:24]
    return {**x,"id":key,"key":key,"league":league,"league_name":label,"sport":"football","status":"final",
            "home_id":x["home"],"away_id":x["away"],"start":anchor(x["match_date"]).isoformat(),"season":season}
def eligible(e,events):
    earliest=anchor(e["match_date"])-dt.timedelta(days=370)
    latest=anchor(e["match_date"])-dt.timedelta(days=2)
    return [x for x in events if earliest<=anchor(x["match_date"])<=latest]
def prob_score(m,e,prior):
    y=M.actual(m,*M.score(e));p={o["id"]:o["p"] for o in m["outcomes"]}
    if y not in p:return None
    q=Counter(M.actual(m,*M.score(x)) for x in prior[-300:]);den=sum(q[k] for k in p)+len(p)
    base={k:(q[k]+1)/den for k in p};top=max(p,key=p.get);bt=max(base,key=base.get)
    bs=lambda v:sum((v[k]-(k==y))**2 for k in p)/len(p)
    return {"hit":int(top==y),"p":p[top],"brier":bs(p),"baseline_hit":int(bt==y),"baseline_brier":bs(base)}
def summary(rows):
    if not rows:return {"n":0}
    return {"n":len(rows),**{k:mean(r[k] for r in rows) for k in rows[0]}}
def binary(p,y):return {"p":p,"observed":int(y),"brier":(p-int(y))**2}
def test_league(l,paths):
    shards=[archive.read(p,{}) for p in paths];shards.sort(key=lambda x:x["season"])
    if len(shards)<3 or int(shards[-1]["season"][:4])-int(shards[-2]["season"][:4])!=1 or int(shards[-2]["season"][:4])-int(shards[-3]["season"][:4])!=1:return None
    last=shards[-1]["season"];dev=shards[-2]["season"]
    events=[to_event(x,l,s["season"]) for s in shards for x in s["matches"]]
    events.sort(key=lambda e:(e["match_date"],e["key"]))
    # Cross-shard duplicate protection: no duplicate date/team pair may train twice.
    unique={(e["match_date"],e["home_id"],e["away_id"]):e for e in events};events=sorted(unique.values(),key=lambda e:(e["match_date"],e["key"]))
    development=[e for e in events if e["season"]==dev];test=[e for e in events if e["season"]==last]
    dev_scores=defaultdict(list); dev_predictions={}
    for e in development:
        prior=eligible(e,events)
        contexts=[M.context(e,prior,p) for p in M.PARAMS]
        if not all(contexts):continue
        dev_predictions[e["key"]]=contexts
        for p,c in zip(M.PARAMS,contexts):
            m=M.football_markets(c,False)[0];dev_scores[p["name"]].append(M.brier(m,M.actual(m,*M.score(e))))
    baseline=M.PARAMS[0];fixed_loss=mean(dev_scores[baseline["name"]]) if dev_scores[baseline["name"]] else 1
    chosen=min((p for p in M.PARAMS if len(dev_scores[p["name"]])>=100 and mean(dev_scores[p["name"]])+.002<fixed_loss),key=lambda p:mean(dev_scores[p["name"]]),default=baseline)
    j=M.PARAMS.index(chosen); evidence=defaultdict(list);be=defaultdict(list);ce=defaultdict(list);bc=defaultdict(list)
    for e in development:
        cs=dev_predictions.get(e["key"])
        if not cs:continue
        c=cs[j]
        for m in M.football_markets(c):
            top=max(m["outcomes"],key=lambda o:o["p"]);y=M.actual(m,*M.score(e));evidence[m["id"]].append(int(top["id"]==y));ce[m["id"]].append((top["id"],top["p"],top["id"]==y))
        for k,p in B.probabilities(c).items():be[k].append(int(B.matches(B.TEMPLATES[k],*M.score(e))));bc[k].append(("yes",p,B.matches(B.TEMPLATES[k],*M.score(e))))
    validation={"holdout_events":len(dev_predictions),"markets":{k:{"n":len(v),"accuracy":mean(v),"confidence_bins":summarize(ce[k])} for k,v in evidence.items()},
                "builder_markets":{k:{"n":len(v),"observed":mean(v),"confidence_bins":summarize(bc[k])} for k,v in be.items()}}
    scores=defaultdict(list);builders=defaultdict(list);fixed=[];bins=defaultdict(list);rows=[]
    # Later-season out-of-sample evidence; separate from preceding development data.
    evidence_test=defaultdict(lambda:{"markets":defaultdict(list),"builder_markets":defaultdict(list)})
    def record_test(name,context,e):
        target=evidence_test[name]
        for m in M.football_markets(context):
            if m["id"] not in {"result","btts","dc_1X","dc_X2","dc_12","total_1.5","total_2.5","total_3.5"}:continue
            y=M.actual(m,*M.score(e));o=max(m["outcomes"],key=lambda x:x["p"])
            target["markets"][m["id"]].append((o["id"],o["p"],o["id"]==y))
        for k,p in B.probabilities(context).items():target["builder_markets"][k].append(("yes",p,B.matches(B.TEMPLATES[k],*M.score(e))))
    for e in test:
        prior=eligible(e,events);c=M.context(e,prior,chosen);base=M.context(e,prior,baseline)
        if c is None or base is None:continue
        record_test(chosen["name"],c,e)
        if chosen!=baseline:record_test(baseline["name"],base,e)
        markets=M.football_markets(c);base_m=M.football_markets(base,False)[0]
        fixed.append(prob_score(base_m,e,prior))
        for m in markets:
            r=prob_score(m,e,prior)
            if r:
                scores[m["id"]].append(r)
                if m["id"]=="result":bins[min(9,int(r["p"]*10))].append(r)
        # Match-day replay anchor used exclusively for counterfactual tickets.
        generated=(anchor(e["match_date"])-dt.timedelta(seconds=1)).isoformat()
        b=B.build_forecast(c,1,validation,generated,chosen["name"],M.VERSION)
        for x in b["combinations"]:builders[x["id"]].append(binary(x["p"],B.matches(x["components"],*M.score(e))))
        rows.append({**e,"forecast_at":generated,"context":c,"markets":markets,"builder":b,"validation":validation,"news_flag":False,"quote":None})
    result=summary(scores["result"]);fixed_result=summary(fixed)
    approved=bool(chosen!=baseline and result.get("n",0)>=100 and result["brier"]+.002<fixed_result["brier"])
    return {"league":l,"canonical_league":H.LEAGUES[l][0],"development_season":dev,"test_season":last,"input_records":len(events),
            "test_input":len(test),"development_events":len(dev_predictions),"candidate":chosen["name"],"candidate_development_brier":{k:mean(v) for k,v in dev_scores.items() if v},
            "result":result,"fixed_result":fixed_result,"research_gate_passed":approved,
            "markets":{k:summary(v) for k,v in scores.items()},"builder_templates":{k:summary(v) for k,v in builders.items()},
            "result_calibration":{str(k):summary(v) for k,v in bins.items()},"test_last_date":max((e["match_date"] for e in test),default=None),"ticket_evidence":{name:{kind:{k:summarize(v) for k,v in m.items()} for kind,m in x.items()} for name,x in evidence_test.items()},"rows":rows,"input_hashes":[s["source_sha256"] for s in shards]}
def replay_tickets(results):
    days=defaultdict(list);lookup={}
    for r in results:
        for x in r.get("rows",[]):days[x["match_date"]].append(x);lookup[x["key"]]=x
    tickets={}
    for d,rows in sorted(days.items()):
        now=(anchor(d)-dt.timedelta(seconds=1)).isoformat();keys={r["key"] for r in rows}
        with patch.object(run,"now_iso",return_value=now):run.make_parlays(rows,d,tickets,keys)
        B.select_tickets(rows,d,tickets,keys,now)
        B.select_btts_win(rows,d,tickets,keys,now)
    by=defaultdict(list)
    for t in tickets.values():
        hits=[]
        for l in t["legs"]:
            e=lookup[l["event_key"]]
            if l["market_id"]=="builder":hits.append(B.matches(B.TEMPLATES[l["outcome_id"]],*M.score(e)))
            else:
                m=next(m for m in e["markets"] if m["id"]==l["market_id"])
                hits.append(M.actual(m,*M.score(e))==l["outcome_id"])
        t["status"]="won" if all(hits) else "lost"
        by[t.get("kind","standard")+":"+t["tier"]].append(binary(t["joint_estimate"],all(hits)))
    from .tickets import portfolio
    return {k:summary(v) for k,v in sorted(by.items())},portfolio(tickets.values())
def main():
    p=argparse.ArgumentParser();p.add_argument("--all",action="store_true");a=p.parse_args()
    state=H.STATE.parent/"benchmarks";state.mkdir(parents=True,exist_ok=True)
    tested=[]
    for l in H.LEAGUES:
        paths=sorted((H.STATE/l).glob("*.json.gz"))
        if len(paths)<3:continue
        cache=state/(l+".json.gz");prev=archive.read(cache,{})
        hashes=[archive.read(v,{})["source_sha256"] for v in paths]
        if prev.get("input_hashes")==hashes and prev.get("engine_version")==M.VERSION:continue
        r=test_league(l,paths)
        if r:
            r["engine_version"]=M.VERSION;archive.write(cache,r,True);tested.append(l)
            print(l,r["result"],flush=True)
        if tested and not a.all:break
    results=[archive.read(x,{}) for x in sorted(state.glob("*.json.gz"))]
    total=sum(r["result"].get("n",0) for r in results)
    aggregate={k:sum(r["result"].get("n",0)*r["result"].get(k,0) for r in results)/total for k in ("hit","brier","baseline_hit","baseline_brier")} if total else {}
    aggregate["n"]=total
    ticket_metrics,portfolio_metrics=replay_tickets(results)
    report={"schema":1,"engine_version":M.VERSION,"source":"OpenFootball CC0-1.0","generated_at":dt.datetime.now(UTC).isoformat(),
            "scope":"Counterfactual chronological results-only replay; date-only forecasts before match day, two-day availability lag; development season selects candidate, subsequent season tests. No odds or actual historical predictions. Not ROI.",
            "aggregate":aggregate,"competitions":[{k:v for k,v in r.items() if k!="rows"} for r in results],
            "tickets":ticket_metrics,"daily_portfolio":portfolio_metrics,"promoted_to_live":False}
    # A seeded independent report remains visible while the autonomous runner
    # reconstructs caches one competition at a time; never replace it with a
    # partial league set. Replacements retain the same or broader coverage.
    old=json.loads(REPORT.read_text()) if REPORT.exists() else {}
    old_leagues={x["league"] for x in old.get("competitions",[])}
    new_leagues={x["league"] for x in report["competitions"]}
    if old_leagues<=new_leagues:archive.write(REPORT,report)
    print("Research",total,"tested outcomes; rebuilt",tested)
if __name__=="__main__":main()
