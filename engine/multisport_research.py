"""Chronological date-only score replay; no odds, no cross-provider identity assumptions."""
import datetime as dt, json
from collections import defaultdict
from bisect import bisect_right
from . import multisport as S, archive, model as M
from .evidence import summarize
from backtest import score_market, groupmarket, stats
def events(shard):
    for r in shard["matches"]:
        yield {**r,"league":shard["league"],"sport":shard["sport"],"status":"final",
               "home_id":r["home"],"away_id":r["away"],"start":r["match_date"]+"T12:00:00+00:00","season":int(shard["season"])}
def evaluate(shards):
    allrows=sorted([e for sh in shards for e in events(sh)],key=lambda e:(e["start"],e["id"]))
    years=sorted({e["season"] for e in allrows})
    if len(years)<3:return None
    # Ignore newest partial season, select latest three complete consecutive seasons.
    years=[y for y in years if sum(e["season"]==y for e in allrows)>= {"nba":900,"nfl":230,"mlb":2000}[shards[0]["league"]]]
    pairs=[(y-2,y-1,y) for y in years if y-1 in years and y-2 in years]
    if not pairs:return None
    warm,dev,test=pairs[-1]
    allrows=[e for e in allrows if warm<=e["season"]<=test]
    dates=[e["start"][:10] for e in allrows]
    models=[M.PARAMS[0],M.PARAMS[-1]]; development=[[],[]]; testrows=defaultdict(list); fixed=[]; evidence=defaultdict(list); tested=defaultdict(list)
    def prior(e):
        cutoff=(dt.date.fromisoformat(e["start"][:10])-dt.timedelta(days=2)).isoformat()
        end=bisect_right(dates,cutoff)
        # Entire warmup and last 850 games, bounded date-only information.
        return allrows[max(0,end-850):end]
    def get(e,prior,p,full):
        return M.predict(e,prior,p,full)
    for e in allrows:
        if e["season"]!=dev:continue
        h=prior(e); preds=[get(e,h,p,False) for p in models]
        if not all(preds):continue
        for i,v in enumerate(preds):development[i].append(score_market(v[1][0],e,h[-300:]))
    if len(development[0])<50:return None
    losses=[sum(r["brier"] for r in x)/len(x) for x in development]
    chosen=int(losses[1]+.002<losses[0]); model=models[chosen]
    for r in development[chosen]:evidence["result"].append((r["outcome"],r["p"],r["hit"]))
    for e in allrows:
        if e["season"]!=test:continue
        h=prior(e); a=get(e,h,model,True); b=get(e,h,models[0],False)
        if not a or not b:continue
        for m in a[1]:
            r=score_market(m,e,h[-300:])
            if r:testrows[groupmarket(m["id"],e["sport"])].append(r)
        fixed_row=score_market(b[1][0],e,h[-300:]);fixed.append(fixed_row)
        selected_row=score_market(a[1][0],e,h[-300:])
        tested[models[0]["name"]].append((fixed_row["outcome"],fixed_row["p"],fixed_row["hit"]))
        if chosen:tested[model["name"]].append((selected_row["outcome"],selected_row["p"],selected_row["hit"]))
    if not fixed:return None
    return {"league":shards[0]["league"],"warmup_season":warm,"development_season":dev,"test_season":test,"candidate":model["name"],
            "development_count":len(development[0]),"development_brier":losses,"result":stats(testrows["result"]),"fixed_result":stats(fixed),
            "markets":{k:stats(v) for k,v in testrows.items()},"market_count":sum(map(len,testrows.values())),
            "development_confidence_bins":summarize(evidence["result"]),"test_last_date":max(e["start"][:10] for e in allrows if e["season"]==test),"ticket_evidence":{name:{"markets":{"result":summarize(v)}} for name,v in tested.items()}}
def main():
    report={"schema":1,"model_version":M.VERSION,"scope":"Retrospective results only; two calendar-day lag, previous 850 games maximum, candidate chosen on earlier season; no historical odds, injuries, news or live calibration. Older NBA data is research only, not current live training.","leagues":{}}
    for l in S.SOURCES:
        shards=[archive.read(p,{}) for p in sorted((S.STATE/l).glob("*.json.gz"))]
        if shards:
            cache=S.STATE/"benchmarks"/(l+".json.gz")
            old=archive.read(cache,{})
            hashes=[v["source_sha256"] for v in shards]
            if old.get("hashes")==hashes and old.get("model_version")==M.VERSION and (old.get("report") is None or old["report"].get("ticket_evidence")):r=old.get("report")
            else:
                r=evaluate(shards)
                archive.write(cache,{"hashes":hashes,"model_version":M.VERSION,"report":r},True)
            if r:report["leagues"][l]=r;print(l,r["result"]["n"],flush=True)
    archive.write(S.ROOT/"site"/"data"/"multisport-research.json",report)
if __name__=="__main__":main()
