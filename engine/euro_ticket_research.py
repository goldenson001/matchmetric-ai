"""Chronological, midnight-as-of replay of both ticket policies.
Only aggregate evidence is published; no raw source rows or prices are shared.
"""
import datetime as dt
from collections import defaultdict
from unittest.mock import patch
from . import model as M, builder as B, tickets as T, run
from .evidence import summarize
from .feed import TZ
from .identity import moment

LEGACY={
    "standard":[("conservative","Conservative",.85,1.001,2),("balanced","Balanced",.80,.85,3),("higher","Higher risk",.70,.80,3)],
    "builder":[("conservative","Higher confidence builder",.65,1.001,2),("balanced","Balanced builder",.50,.65,2),("higher","Higher-risk builder",.35,.50,2)],
    "btts_win":[("special","BTTS + win",.35,1.001,2)]
}
ALLOWED={"result","btts","dc_1X","dc_X2","dc_12","total_1.5","total_2.5","total_3.5"}
def anchor(e):
    day=moment(e["start"]).astimezone(TZ).date()
    return day.isoformat(),dt.datetime.combine(day,dt.time(0,12),TZ).isoformat()
def collect(bins,markets,combos,e):
    for m in markets:
        if m["id"] not in ALLOWED:continue
        y=M.actual(m,*M.score(e))
        o=max(m["outcomes"],key=lambda x:x["p"])
        bins["markets"][m["id"]].append((o["id"],o["p"],o["id"]==y))
    for k,p in combos.items():bins["builder_markets"][k].append(("yes",round(p,6),B.matches(B.TEMPLATES[k],*M.score(e))))
def frozen(bins):
    return {kind:{k:{"n":len(v),"bins":summarize(v)} for k,v in values.items()} for kind,values in bins.items()}
def report_for(bins,model):
    return {"model":model,**{kind:{k:{"n":v["n"],"confidence_bins":v["bins"]} for k,v in values.items()} for kind,values in bins.items()}}
def replay(groups,reports):
    days=defaultdict(list);actual={};coverage=0
    for league,items in groups.items():
        if league not in reports:continue
        selected=reports[league]["candidate"];history=[];dev_report={}
        dev={p["name"]:{k:defaultdict(list) for k in ("markets","builder_markets")} for p in (M.PARAMS[0],M.PARAMS[-1])}
        test={p["name"]:{k:defaultdict(list) for k in ("markets","builder_markets")} for p in (M.PARAMS[0],M.PARAMS[-1])}
        for e in sorted(items,key=lambda e:e["start"]):
            if e["season"]=="2023/2024":history.append(e);continue
            day,now=anchor(e)
            if moment(now)>=moment(e["start"]):history.append(e);continue
            for params in (M.PARAMS[0],M.PARAMS[-1]):
                name=params["name"]
                ctx=M.context(e,history[-850:],params,as_of=now)
                if ctx is None or min(ctx["home_matches"],ctx["away_matches"])<7:continue
                markets=M.football_markets(ctx,"tickets");combos=B.probabilities(ctx)
                if e["season"]=="2024/2025":collect(dev[name],markets,combos,e);continue
                if e["season"]!="2025/2026":continue
                collect(test[name],markets,combos,e)
                if name!=selected:continue
                if name not in dev_report:dev_report[name]=report_for(frozen(dev[name]),name)
                rep=dev_report[name]
                key=M.event_key(e)
                row={**e,"key":key,"league_name":league,"forecast_at":now,"model":name,"context":ctx,"markets":markets,"validation":rep,
                     "builder":B.build_forecast(ctx,1,rep,now,name,M.VERSION),"news_flag":False}
                days[day].append(row);actual[key]=e;coverage+=1
            history.append(e)
        reports[league]["ticket_evidence"]={name:frozen(bins) for name,bins in test.items()}
    out={}
    for policy,tiers in (("legacy",LEGACY),("joint-v1",T.POLICIES)):
        ledger={}
        for day,rows in sorted(days.items()):
            now=anchor(rows[0])[1];keys={r["key"] for r in rows}
            with patch.object(run,"now_iso",return_value=now):standard=run.standard_candidates(rows,keys)
            builders=B.candidates(rows,keys,now)
            for kind,options in (("standard",standard),("builder",builders),("btts_win",[x for x in builders if x["outcome_id"] in B.WIN_KEYS])):
                T.compose(options,day,ledger,kind,tiers[kind],now)
        data=defaultdict(list)
        for t in ledger.values():
            flags=[]
            for leg in t["legs"]:
                e=actual[leg["event_key"]]
                if leg["market_id"]=="builder":y=B.matches(B.TEMPLATES[leg["outcome_id"]],*M.score(e))
                else:
                    m=next(m for m in next(r for r in days[t["date"]] if r["key"]==leg["event_key"])["markets"] if m["id"]==leg["market_id"])
                    y=M.actual(m,*M.score(e))==leg["outcome_id"]
                flags.append(y)
            won=all(flags);t["status"]="won" if won else "lost"
            data[t["kind"]+":"+t["tier"]].append((t["joint_estimate"],int(won)))
        out[policy]={"tiers":{k:{"n":len(v),"wins":sum(y for _,y in v),"observed":sum(y for _,y in v)/len(v),"mean_estimate":sum(p for p,_ in v)/len(v),"brier":sum((p-y)**2 for p,y in v)/len(v)} for k,v in data.items()},"portfolio":T.portfolio(ledger.values())}
    return {"forecastable_matches":coverage,"days":len(days),"policies":out,
            "scope":"00:12 Brussels match-day retrospective snapshots; 2023/24 warmup, 2024/25 evidence and model selection, 2025/26 untouched season replay. Six-hour embargo. Same options and evidence for policies, no historical news, odds or lineups. No ROI; tier estimates are not observed rates. Both fixed models have separately measured out-of-sample market evidence."}
