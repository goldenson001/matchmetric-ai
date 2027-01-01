"""Fixed basketball Elo challenger. Research only; production forecasts never changed."""
import datetime as dt
import hashlib
import math
from collections import defaultdict
from . import model, archive
from .identity import family, moment, dedupe_finals

VERSION="basketball-elo-v1"
LAG=dt.timedelta(hours=6)
MIN_GAMES=7
LEAGUES={"nba","mens-college-basketball","womens-college-basketball","wnba"}

class Ratings:
    def __init__(self):
        self.rating=defaultdict(lambda:1500.)
        self.count=defaultdict(int)
    def teams(self,e):return tuple(model.model_team(e,s) for s in ("home","away"))
    def p(self,e):
        h,a=self.teams(e)
        return 1/(1+10**((self.rating[a]-self.rating[h]-(0 if e.get("neutral") is True else 65))/400))
    def update(self,e):
        h,a=self.teams(e); p=self.p(e)
        # Fixed, predeclared update; no tuning on the evaluation period.
        delta=24*(int(e["home_score"]>e["away_score"])-p)
        self.rating[h]+=delta;self.rating[a]-=delta
        self.count[h]+=1;self.count[a]+=1
    def forecast(self,e):
        h,a=self.teams(e)
        if min(self.count[h],self.count[a])<MIN_GAMES:return None
        return round(self.p(e),6)

class AsOf:
    def __init__(self,history):
        rows,_=dedupe_finals([e for e in history if model.valid(e) and e.get("sport")=="basketball" and family(e["league"]) in LEAGUES])
        self.rows=defaultdict(list)
        for e in rows:self.rows[family(e["league"])].append(e)
        self.ratings=defaultdict(Ratings);self.cursor=defaultdict(int);self.cutoffs={}
    def forecast(self,e,as_of):
        k=family(e["league"]); cutoff=min(moment(e["start"]),moment(as_of))-LAG
        if k not in LEAGUES or e.get("sport")!="basketball":return None
        if k in self.cutoffs and cutoff<self.cutoffs[k]:
            raise ValueError("Challenger requires nondecreasing as-of cutoffs per league")
        self.cutoffs[k]=cutoff
        rows=self.rows[k];r=self.ratings[k];i=self.cursor[k]
        while i<len(rows) and moment(rows[i]["start"])<=cutoff:
            r.update(rows[i]);i+=1
        self.cursor[k]=i
        p=r.forecast(e)
        if p is None:return None
        return {"version":VERSION,"forecast_at":as_of,"history_cutoff":cutoff.isoformat(),"home_p":p,"away_p":round(1-p,6),"team_games":list(r.count[t] for t in r.teams(e))}

def metrics(pairs):
    n=len(pairs)
    if not n:return {"n":0}
    out={"n":n}
    for j,key in ((0,"incumbent"),(1,"challenger")):
        out[key+"_brier"]=sum((v[j]-v[2])**2 for v in pairs)/n
        out[key+"_accuracy"]=sum(int((v[j]>=.5)==bool(v[2])) for v in pairs)/n
        out[key+"_logloss"]=-sum(math.log(max(1e-12,v[j] if v[2] else 1-v[j])) for v in pairs)/n
    # Match-level paired comparison, day-block confidence interval calculated
    # from independent day blocks, not markets within a match.
    blocks=defaultdict(list)
    for a,b,y,d in pairs:blocks[d].append((a-y)**2-(b-y)**2)
    gains=[sum(v)/len(v) for v in blocks.values()]
    out["days"]=len(gains)
    out["mean_day_brier_gain"]=sum(gains)/len(gains)
    if len(gains)>1:
        from statistics import stdev
        half=1.96*stdev(gains)/math.sqrt(len(gains))
        out["approx_day_gain_interval"]=[out["mean_day_brier_gain"]-half,out["mean_day_brier_gain"]+half]
    return out

def prospective(ledger):
    groups=defaultdict(list);counts=defaultdict(int)
    for row in ledger.values():
        c=row.get("challenger")
        if not c or c.get("version")!=VERSION or row.get("superseded_by"):continue
        k=family(row["league"]);counts[k]+=1
        if not row.get("settled"):continue
        m=next((m for m in row["markets"] if m["id"]=="result"),{})
        p=next((o["p"] for o in m.get("outcomes",[]) if o["id"]=="home"),None)
        if p is not None and m.get("actual") in ("home","away"):
            groups[k].append((p,c["home_p"],int(m["actual"]=="home"),row["start"][:10]))
    return {k:{"issued":n,**metrics(groups[k]),"promotion":"review_required"} for k,n in counts.items()}

def historical(cache,output):
    # Fixed settings; final 30% of real chronological data, at most 650
    # evaluations per league for bounded CI cost. No odds or live snapshots.
    result={"version":VERSION,"scope":"Retrospective scores-only fixed Elo vs fixed balanced score model, same fixtures, six-hour assumed result lag. Final 30% of imported snapshot, max 650 per league. Not current tuned production or prospective performance.","leagues":{}}
    for path in sorted(cache.glob("*-2027.json.gz")):
        raw=archive.read(path,{})
        rows,_=dedupe_finals([e for e in raw.get("rows",[]) if model.valid(e)])
        if len(rows)<100:continue
        rows.sort(key=lambda e:moment(e["start"]))
        runner=AsOf(rows); pairs=[]; skipped=0; start=max(int(len(rows)*.7),len(rows)-650)
        for i,e in enumerate(rows[start:],start):
            c=runner.forecast(e,e["start"])
            pr=model.predict(e,rows[:i],model.PARAMS[0],False,as_of=e["start"])
            if not c or not pr:skipped+=1;continue
            p=next(o["p"] for o in pr[1][0]["outcomes"] if o["id"]=="home")
            pairs.append((p,c["home_p"],int(e["home_score"]>e["away_score"]),e["start"][:10]))
        result["leagues"][rows[0]["league"]]={"source":raw.get("source_url"),"source_sha256":raw.get("sha256"),"input_sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"source_rows":len(rows),"test_start":rows[start]["start"],"test_end":rows[-1]["start"],"unpaired":skipped,**metrics(pairs)}
    archive.write(output,result)
    return result

if __name__=="__main__":
    from .college_history import CACHE,ROOT
    import json
    print(json.dumps(historical(CACHE,ROOT/"site"/"data"/"challenger-research.json"),indent=2))
