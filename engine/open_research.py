"""Licensed, pinned research snapshots. No live forecasts are modified."""
import csv
import datetime as dt
import hashlib
import io
import json
import math
import urllib.request
from collections import defaultdict, Counter
from itertools import groupby
from . import model
from .identity import moment, normalize
from .run import PUBLIC, read_json, write_json

ODDS_REPO="https://huggingface.co/datasets/odds-api-io/historical-closing-odds-sample"
ODDS_REV="fff08cee5506c8de0ab03d9f2176b6bb7a6fce47"
HASHES={"events.csv":"a70a82fb126aa9a53e803ab9d52e87736dc6b942f00722adab0437669fb6ebee",
        "closing_odds.csv":"14acef132d924b528afda9797792cdc9e60516d9a624444651d5bbcf75e7e480"}
CHART_REPO="https://huggingface.co/datasets/Damir81/football-charts-results-goal-timing"
CHART_REV="dd5e8d1db46896ee8520c1981bdc0414677fe258"
REVISION=1
LEAGUES={"england-premier-league":"football","usa-nba":"basketball","usa-nhl":"hockey"}

def download(repo,rev,name,expected=None):
    with urllib.request.urlopen(repo+"/resolve/"+rev+"/"+name,timeout=45) as r:
        raw=r.read(15_000_001)
    if len(raw)>15_000_000:raise ValueError("file size limit")
    digest=hashlib.sha256(raw).hexdigest()
    if expected and digest!=expected:raise ValueError("checksum mismatch")
    return list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))),digest

def event(row):
    league=row["league_slug"];sport=LEAGUES[league]
    h,a=int(row["home_score"]),int(row["away_score"])
    home,away=row["home_team"],row["away_team"]
    start=moment(row["kickoff_utc"]).isoformat()
    e={"id":row["event_id"],"league":league,"sport":sport,"start":start,"home":home,"away":away,
       "home_id":normalize(home),"away_id":normalize(away),"home_score":h,"away_score":a,"status":"final"}
    if not model.valid(e) or row["shootout"].lower()=="true" or row["result"]!=model.actual({"id":"result"},h,a):
        return None
    return e

def prices(row,e):
    if row["bookmaker"]!="Bet365" or row["market"]!="ML":return None
    if (row["league_slug"],moment(row["kickoff_utc"]).isoformat(),row["home_team"],row["away_team"],
        int(row["home_score"]),int(row["away_score"]),row["result"])!=(e["league"],e["start"],e["home"],e["away"],e["home_score"],e["away_score"],model.actual({"id":"result"},*model.score(e))):
        raise ValueError("inconsistent odds event")
    keys=("home","draw","away") if e["sport"]=="football" else ("home","away")
    p={k:float(row["price_"+k]) for k in keys}
    if not all(math.isfinite(x) and 1<x<=1000 for x in p.values()):raise ValueError("invalid price")
    return p

def odds_benchmark(events,odds):
    by_id={};excluded=Counter()
    for r in events:
        if r["event_id"] in by_id:raise ValueError("duplicate event ID")
        by_id[r["event_id"]]=event(r)
        if by_id[r["event_id"]] is None:excluded["unsupported_or_inconsistent_result"]+=1
    quotes={}
    for r in odds:
        if r["bookmaker"]!="Bet365" or r["market"]!="ML":continue
        e=by_id.get(r["event_id"])
        if not e:continue
        if r["event_id"] in quotes:raise ValueError("duplicate bookmaker quote")
        try:quotes[r["event_id"]]=prices(r,e)
        except (ValueError,TypeError,KeyError):excluded["invalid_quote"]+=1
    reports={};groups=defaultdict(list)
    for e in by_id.values():
        if e:groups[e["league"]].append(e)
    for league,items in groups.items():
        history=[];stats=[]
        for e in sorted(items,key=lambda e:(e["start"],e["id"])):
            quote=quotes.get(e["id"])
            prediction=model.predict(e,history,model.PARAMS[0],full=False)
            history.append(e)
            if not prediction or not quote:continue
            y=model.actual({"id":"result"},*model.score(e))
            pred={x["id"]:x["p"] for x in prediction[1][0]["outcomes"]}
            implied={k:1/v for k,v in quote.items()};mass=sum(implied.values())
            implied={k:v/mass for k,v in implied.items()}
            loss=lambda p:sum((v-int(k==y))**2 for k,v in p.items())/len(p)
            stats.append((loss(pred),loss(implied),int(max(pred,key=pred.get)==y),int(max(implied,key=implied.get)==y)))
        n=len(stats)
        reports[league]={"source_events":len(items),"priced_events":sum(e["id"] in quotes for e in items),"n":n,
            **({k:sum(v[i] for v in stats)/n for i,k in enumerate(("model_brier","market_brier","model_accuracy","market_accuracy"))} if n else {})}
    return {"source_events":len(events),"source_odds_rows":len(odds),"excluded":dict(excluded),"leagues":reports,
            "bookmaker":"Bet365","model":model.VERSION+" balanced (fixed)","scope":"Matched moneylines only; prior scores at least six hours earlier. Closing prices are an independent benchmark, not inputs. No historical combination odds. NHL shootouts excluded rather than invent scores."}

def chart_benchmark(rows):
    # Date-only conservative availability: no same-day or previous-day results used.
    groups=defaultdict(dict);bad=0;conflicts=set()
    for r in rows:
        try:
            league=r["league"];day=dt.date.fromisoformat(r["match_date"])
            h,a=map(int,r["ht_result"].split(":"));fh,fa=int(r["home_goals"]),int(r["away_goals"])
            home,away=normalize(r["home_team"]),normalize(r["away_team"])
            if not home or not away or home==away or not (0<=h<=fh and 0<=a<=fa) or (fh,fa)!=tuple(map(int,r["ft_result"].split(":"))):raise ValueError()
            key=(day,home,away);v=(h,a,fh,fa)
            if key in groups[league] and groups[league][key]!=v:conflicts.add((league,key))
            groups[league][key]=v
        except (KeyError,ValueError,TypeError):bad+=1
    for league,key in conflicts:groups[league].pop(key,None)
    report={};total=Counter()
    for league,items in groups.items():
        previous=[];pos=0;team=defaultdict(lambda:[0,0,0]);league_stats=[0,0,0];s=Counter()
        for day,batch in groupby(sorted(items),key=lambda k:k[0]):
            while pos<len(previous) and previous[pos][0]<=day-dt.timedelta(days=2):
                _,home,away,h,a=previous[pos];pos+=1
                league_stats[0]+=1;league_stats[1]+=h;league_stats[2]+=a
                for t,g,c in ((home,h,a),(away,a,h)):
                    team[t][0]+=1;team[t][1]+=g;team[t][2]+=c
            for key in batch:
                _,home,away=key;h,a,fh,fa=items[key]
                previous.append((day,home,away,h,a))
                s["valid"]+=1
                s["btts_home_win"]+=int(fh>fa>0);s["btts_away_win"]+=int(fa>fh>0)
                s["btts_home_or_draw"]+=int(fh>=fa>0);s["btts_away_or_draw"]+=int(fa>=fh>0)
                s["btts_over_2_5"]+=int(min(fh,fa)>0 and fh+fa>2)
                n,gh,ga=league_stats;nh,sh,ch=team[home];na,sa,ca=team[away]
                if n<20 or min(nh,na)<4:continue
                mh,ma=gh/n,ga/n;prior=(mh+ma)/2
                team_h=max(.01,((sh+6*prior)/(nh+6)+(ca+6*prior)/(na+6))/2+(mh-ma)/2)
                team_a=max(.01,((sa+6*prior)/(na+6)+(ch+6*prior)/(nh+6))/2-(mh-ma)/2)
                y=int(h+a>0)
                p=1-math.exp(-team_h-team_a);base=1-math.exp(-mh-ma)
                s["n"]+=1;s["brier_sum"]+=(p-y)**2;s["base_sum"]+=(base-y)**2
        total.update(s);report[league]={"valid":s["valid"],"n":s["n"]}
    n=total["n"];valid=total["valid"]
    if not n or not valid:raise ValueError("no valid evaluation")
    return {"source_rows":len(rows),"valid":valid,"invalid":bad,"conflicts":len(conflicts),"leagues":len(report),"n":n,
            "halftime_goal_brier":total["brier_sum"]/n,"baseline_brier":total["base_sum"]/n,
            "combination_frequencies":{k:total[k]/valid for k in ("btts_home_win","btts_away_win","btts_home_or_draw","btts_away_or_draw","btts_over_2_5")},
            "scope":"Half-time at least one goal: chronological score-only replay, prior results at least two days earlier; league-only Poisson baseline. Combination frequencies are descriptive, not selection hit rates or prices."}

def main():
    PUBLIC.mkdir(parents=True,exist_ok=True)
    path=PUBLIC/"open-research.json";out=read_json(path,{})
    sources={"closing_odds":(ODDS_REPO,ODDS_REV),"goal_timing":(CHART_REPO,CHART_REV)}
    for key,(repo,rev) in sources.items():
        old=out.get(key,{})
        if old.get("status")=="verified" and old.get("revision")==rev and old.get("method")==REVISION and old.get("model_version")==model.VERSION:continue
        meta={"source":repo,"revision":rev,"license":"CC BY 4.0","method":REVISION,"model_version":model.VERSION}
        try:
            if key=="closing_odds":
                events,eh=download(repo,rev,"events.csv",HASHES["events.csv"])
                odds,oh=download(repo,rev,"closing_odds.csv",HASHES["closing_odds.csv"])
                result=odds_benchmark(events,odds);hashes={"events.csv":eh,"closing_odds.csv":oh}
                if not any(x["n"] for x in result["leagues"].values()):raise ValueError("no matched evaluations")
            else:
                rows,h=download(repo,rev,"football_charts_matches.csv","08d1a0863d703550fe6e7fb1ef9faed4ea3cea95c664012373b1a1e1f159be10")
                result=chart_benchmark(rows);hashes={"football_charts_matches.csv":h}
            out[key]={**meta,**result,"sha256":hashes,"status":"verified"}
        except Exception as exc:
            out[key]={**meta,"status":"unavailable","error":type(exc).__name__}
            if old.get("status")=="verified":out[key]["last_verified"]=old
        write_json(path,out)
        print(key,out[key]["status"])
if __name__=="__main__":main()
