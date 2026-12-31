"""ODbL European historical score/closing-odds benchmark. Aggregate output only."""
import csv, io, hashlib, math, urllib.request
from collections import defaultdict, Counter
from . import model as M, builder as B
from .identity import moment
from .evidence import summarize
from .run import PUBLIC, read_json, write_json

REPO="https://huggingface.co/datasets/minmaxxxer/european-soccer-database-2016-2026"
REV="7eb7b9436e3594b5096b41a9eacaffcbc2fb0eb1"
SHA="8ecc6eee4685b6af63c283f002364db8d45f5454bf0bce6a821f55e2b2154333"
METHOD=3
LEAGUES={"1":"bel.1","1729":"eng.1","4769":"fra.1","7809":"ol:bl1","10257":"ita.1",
         "13274":"ned.1","15722":"pol.1","17642":"por.1","19694":"sco.1","21518":"esp.1","24558":"sui.1"}
def download():
    with urllib.request.urlopen(f"{REPO}/resolve/{REV}/Match.csv",timeout=30) as r:b=r.read(15_000_001)
    if len(b)>15_000_000 or hashlib.sha256(b).hexdigest()!=SHA:raise ValueError("checksum or size")
    return b
def parse(raw):
    rows=list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    groups=defaultdict(list);seen=set();excluded=Counter()
    for r in rows:
        try:
            if r["season"] not in ("2023/2024","2024/2025","2025/2026"):continue
            if r["phase"]!="Regular season" or r["decided"]:excluded["not_regular_regulation"]+=1;continue
            league=LEAGUES[r["league_id"]];h,a=int(r["home_team_goal"]),int(r["away_team_goal"]);home,away=r["home_team_api_id"],r["away_team_api_id"]
            start=moment(r["kickoff_utc"].replace(" ","T")+"Z").isoformat()
            if home==away or not home or not away or not (0<=h<=30 and 0<=a<=30):raise ValueError()
            k=r["match_api_id"]
            if k in seen:raise RuntimeError("duplicate match ID")
            seen.add(k)
            e={"id":k,"league":league,"sport":"football","status":"final","home":home,"away":away,"home_id":home,"away_id":away,
                "home_score":h,"away_score":a,"start":start,"season":r["season"]}
            try:
                q={k:float(r["B365"+v]) for k,v in (("home","H"),("draw","D"),("away","A"))}
                if not all(math.isfinite(x) and 1<x<=1000 for x in q.values()):raise ValueError()
                s=sum(1/x for x in q.values());e["market"]={k:(1/v)/s for k,v in q.items()}
            except (ValueError,TypeError):excluded["unpriced"]+=1
            groups[league].append(e)
        except (ValueError,KeyError,TypeError):excluded["invalid"]+=1
    return groups,len(rows),dict(excluded)
def loss(probs,y):return sum((p-int(k==y))**2 for k,p in probs.items())/len(probs)
def result(m):return {x["id"]:x["p"] for x in m["outcomes"]}
def mean(a):return sum(a)/len(a) if a else None
def analyze(raw):
    groups,count,excluded=parse(raw);reports={}
    for league,items in groups.items():
        history=[];dev=[[],[]];test=[];combo=defaultdict(list);rank=defaultdict(list)
        for e in sorted(items,key=lambda e:e["start"]):
            if e["season"]=="2023/2024":history.append(e);continue
            p=M.predict(e,history[-850:],M.PARAMS[0],False)
            # Fixed alternative candidate. Compare on development, never use test to choose.
            q=M.predict(e,history[-850:],M.PARAMS[-1],False)
            history.append(e)
            if not p or not q:continue
            actual=M.actual({"id":"result"},*M.score(e))
            base,alt=result(p[1][0]),result(q[1][0])
            if e["season"]=="2024/2025":
                dev[0].append(loss(base,actual));dev[1].append(loss(alt,actual));continue
            if e["season"]!="2025/2026":continue
            use_alt=len(dev[0])>=100 and mean(dev[1])+.002<mean(dev[0])
            selected=q if use_alt else p;prob=alt if use_alt else base
            if "market" in e:
                market=e["market"]
                test.append((loss(base,actual),loss(prob,actual),loss(market,actual),int(max(base,key=base.get)==actual),int(max(prob,key=prob.get)==actual),int(max(market,key=market.get)==actual)))
            # Separate probability validation (no fabricated joint bookmaker prices).
            for key,pr in B.probabilities(selected[0]).items():
                if key not in B.WIN_KEYS|B.DC_KEYS|B.OVER_KEYS:continue
                y=B.matches(B.TEMPLATES[key],*M.score(e));combo[key].append((pr,int(y)))
                rank[key].append(("yes",pr,y))
        if not test:continue
        n=len(test);use_alt=len(dev[0])>=100 and mean(dev[1])+.002<mean(dev[0])
        reports[league]={"n":n,"test_last_date":max(e["start"][:10] for e in items if e["season"]=="2025/2026"),"development_n":len(dev[0]),"development_brier":[mean(v) for v in dev],"candidate":M.PARAMS[-1 if use_alt else 0]["name"],
                        **{k:mean([x[i] for x in test]) for i,k in enumerate(("balanced_brier","candidate_brier","market_brier","balanced_accuracy","candidate_accuracy","market_accuracy"))},
                        "combinations":{k:{"n":len(v),"brier":mean([(p-y)**2 for p,y in v]),"observed":mean([y for _,y in v]),"mean_probability":mean([p for p,_ in v]),"bins":summarize(rank[k])} for k,v in combo.items()}}
    from .euro_ticket_research import replay
    ticket_replay=replay(groups,reports)
    n=sum(v["n"] for v in reports.values())
    if not n:raise ValueError("no valid evaluation")
    return {"source_rows":count,"excluded":excluded,"leagues":reports,"n":n,"ticket_replay":ticket_replay,
            **{k:sum(v[k]*v["n"] for v in reports.values())/n for k in ("balanced_brier","candidate_brier","market_brier","balanced_accuracy","candidate_accuracy","market_accuracy")},
            "scope":"11 leagues, 2023/24 warm-up, 2024/25 development, 2025/26 held-forward test. Fixed balanced vs earlier-selected opponent-adjusted model, Bet365 no-vig closing moneyline benchmark. Exact UTC kickoff and six-hour score embargo. Closing capture time unavailable; never a pre-match input. Joint score outcomes are evaluated without any fake bookmaker combination odds. Aggregate derived statistics only."}
def main(raw=None):
    path=PUBLIC/"euro-odds-research.json";old=read_json(path,{})
    meta={"source":REPO,"license":"ODbL 1.0; aggregate produced work, source attribution","revision":REV,"sha256":SHA,"method":METHOD,"model_version":M.VERSION}
    if old.get("status")=="verified" and all(old.get(k)==v for k,v in meta.items()):return old
    try:
        raw=raw or download()
        if hashlib.sha256(raw).hexdigest()!=SHA:raise ValueError("checksum")
        out={**meta,**analyze(raw),"status":"verified"}
    except Exception as e:out={**meta,"status":"unavailable","error":type(e).__name__}
    write_json(path,out);print("European odds benchmark",out.get("status"),out.get("n"));return out
if __name__=="__main__":main()
