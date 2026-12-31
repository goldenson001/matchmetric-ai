"""Research-only free sample from Football Charts; publish aggregate metrics only."""
import csv, hashlib, io, json, math, urllib.request, zipfile
from collections import defaultdict, Counter
from . import model
from .identity import normalize, moment
from .run import PUBLIC, read_json, write_json

SOURCE="https://www.football-charts.com/data"
URL="https://www.football-charts.com/samples/fc-odds-archive-sample-germany2-2024-25.zip"
SHA="f7da7f8aa9547fa282172c060514a6eb54e28142d63ac7c2e9b9b64e13c1a0b5"
PREFIX="fc-odds-archive-sample-germany2-2024-25/"
METHOD=1

def read_sample(raw):
    if hashlib.sha256(raw).hexdigest()!=SHA:raise ValueError("archive checksum mismatch")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        manifest=json.loads(z.read(PREFIX+"MANIFEST.json"));files={x["name"]:x for x in manifest["files"]}
        result={}
        for name in ("matches.csv","odds_bts.csv","odds_ou.csv"):
            if z.getinfo(PREFIX+name).file_size>8_000_000:raise ValueError("file limit")
            b=z.read(PREFIX+name)
            if hashlib.sha256(b).hexdigest()!=files[name]["sha256"]:raise ValueError("manifest checksum mismatch")
            result[name]=list(csv.DictReader(io.StringIO(b.decode("utf-8-sig"))))
    return result

def analyze(data):
    events={};stats=defaultdict(list);exclusions=Counter()
    for r in data["matches.csv"]:
        h,a=int(r["home_goals"]),int(r["away_goals"])
        e={"league":"germany2","sport":"football","id":r["op_id"],"start":moment(r["match_date"]+"T"+r["kickoff_time"]+":00Z").isoformat(),
           "home":r["home_team"],"away":r["away_team"],"home_id":normalize(r["home_team"]),"away_id":normalize(r["away_team"]),"home_score":h,"away_score":a,"status":"final"}
        if not model.valid(e) or r["ft_result"]!=f"{h}:{a}" or e["id"] in events:raise ValueError("invalid event")
        events[e["id"]]=e
    quotes={}
    for name,market,book,pair in (("odds_bts.csv","btts","bwin.fr",("yes","no")),("odds_ou.csv","total_2.5","bet365",("over","under"))):
        for r in data[name]:
            if r["bookmaker"]!=book or (market=="total_2.5" and (r["scope"]!="ft" or float(r["line"])!=2.5)):continue
            try:
                e=events[r["op_id"]];k=(e["id"],market)
                if (r["home_team"],r["away_team"],r["match_date"],r["ft_result"])!=(e["home"],e["away"],e["start"][:10],f'{e["home_score"]}:{e["away_score"]}'):raise ValueError()
                if not moment(r["open_at"])<=moment(r["close_at"])<moment(e["start"]):raise ValueError()
                v=[float(r["close_"+p]) for p in pair]
                if not all(math.isfinite(x) and 1<x<=1000 for x in v):raise ValueError()
                if k in quotes:raise RuntimeError("duplicate quote")
                quotes[k]=[1/x for x in v]
            except (ValueError,TypeError,KeyError):exclusions[market]+=1
    history=[]
    for e in sorted(events.values(),key=lambda x:x["start"]):
        pr=model.predict(e,history,model.PARAMS[0],full=False);history.append(e)
        if not pr:continue
        for m in pr[1]:
            q=quotes.get((e["id"],m["id"]))
            if not q:continue
            p={x["id"]:x["p"] for x in m["outcomes"]}["yes"]
            y=int(model.actual(m,*model.score(e))=="yes");baseline=q[0]/sum(q)
            stats[m["id"]].append(((p-y)**2,(baseline-y)**2,int((p>=.5)==bool(y)),int((baseline>=.5)==bool(y))))
    return {"source_events":len(events),"raw_btts_rows":len(data["odds_bts.csv"]),"raw_totals_rows":len(data["odds_ou.csv"]),"excluded_quotes":dict(exclusions),
            "markets":{k:{"n":len(s),"bookmaker":"bwin.fr" if k=="btts" else "bet365",**{key:sum(x[i] for x in s)/len(s) for i,key in enumerate(("model_brier","market_brier","model_accuracy","market_accuracy"))}} for k,s in stats.items()},
            "scope":"2. Bundesliga 2024–25. Fixed balanced model, earlier results only with six-hour gap. Validated pre-kickoff closing timestamps; market benchmark from different forecast time. Fixed bookmaker per market (bwin.fr has highest BTTS coverage); no retrospective best price selection. No joint BTTS+win/DC/total price fields."}

def main():
    path=PUBLIC/"btts-price-research.json";old=read_json(path,{})
    if old.get("status")=="verified" and old.get("sha256")==SHA and old.get("method")==METHOD and old.get("model_version")==model.VERSION:return
    meta={"source":SOURCE,"attribution":"Data by football-charts.com","license":"Free sample: evaluation and research; aggregate results only","sha256":SHA,"method":METHOD,"model_version":model.VERSION}
    try:
        with urllib.request.urlopen(URL,timeout=30) as r:raw=r.read(8_000_001)
        if len(raw)>8_000_000:raise ValueError("size limit")
        result=analyze(read_sample(raw))
        if not result["markets"]:raise ValueError("no valid benchmarks")
        out={**meta,**result,"status":"verified"}
    except Exception as e:out={**meta,"status":"unavailable","error":type(e).__name__}
    write_json(path,out);print("BTTS price sample:",out["status"])
if __name__=="__main__":main()
