"""Additional market research. Frozen score-model derivatives and separately
timestamped statistical forecasts. Never infer corners or player events from goals."""
import datetime as dt
import math
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from . import model, feed
from .identity import family, moment

VERSION=1
STATS={
    "corners":(("wonCorners","cornerKicks","corners"),"Corners",(7.5,8.5,9.5,10.5,11.5),(2.5,3.5,4.5,5.5)),
    "shots":(("totalShots","shotsTotal"),"Shots",(19.5,21.5,23.5,25.5,27.5),(7.5,9.5,11.5,13.5)),
    "target":(("shotsOnTarget","shotsOnGoal"),"Shots on target",(5.5,6.5,7.5,8.5,9.5),(1.5,2.5,3.5,4.5)),
    "yellow":(("yellowCards",),"Yellow cards",(2.5,3.5,4.5,5.5),(0.5,1.5,2.5,3.5)),
    "red":(("redCards",),"Red cards",(0.5,),(0.5,)),
    "fouls":(("foulsCommitted","fouls"),"Fouls",(19.5,21.5,23.5,25.5),(8.5,10.5,12.5)),
    "offsides":(("offsides",),"Offsides",(1.5,2.5,3.5,4.5),(0.5,1.5,2.5)),
}
# Fixed, non-redundant same-match corner scenarios. Evaluate paired
# observations directly; multiplying correlated team/total marginals is invalid.
CORNER_COMBOS={
    "stat_corners_combo_both_3":("Both teams 3+ corners",lambda h,a:h>=3 and a>=3),
    "stat_corners_combo_both_4":("Both teams 4+ corners",lambda h,a:h>=4 and a>=4),
    "stat_corners_combo_home3_total9":("Home 3+ corners + total 9+",lambda h,a:h>=3 and h+a>=9),
    "stat_corners_combo_away3_total9":("Away 3+ corners + total 9+",lambda h,a:a>=3 and h+a>=9),
    "stat_corners_combo_home4_total10":("Home 4+ corners + total 10+",lambda h,a:h>=4 and h+a>=10),
    "stat_corners_combo_away4_total10":("Away 4+ corners + total 10+",lambda h,a:a>=4 and h+a>=10),
    "stat_corners_combo_home_most_total8":("Home most corners + total 8+",lambda h,a:h>a and h+a>=8),
    "stat_corners_combo_away_most_total8":("Away most corners + total 8+",lambda h,a:a>h and h+a>=8),
    "stat_corners_combo_both3_total9":("Both teams 3+ corners + total 9+",lambda h,a:h>=3 and a>=3 and h+a>=9),
}
PLAYER={"goal":(("totalGoals","goals"),"To score"),"assist":(("goalAssists","assists"),"To assist"),
        "target":(("shotsOnTarget","shotsOnGoal"),"1+ shot on target")}
SOCCER={x[2] for x in feed.LEAGUES if x[0]=="football"}

def result(h,a):return "home" if h>a else "away" if h<a else "draw"
def score_specs():
    entries=[]
    for line in (.5,1.5,2.5,3.5,4.5,5.5):
        for side in ("home","away","draw"):
            for over in (True,False):
                entries.append((f"ext_result_{side}_{'over' if over else 'under'}_{line}",f"{side.title()} result + {'over' if over else 'under'} {line}",lambda h,a,s=side,l=line,o=over: result(h,a)==s and (h+a>l)==o))
        for b in (True,False):
            for over in (True,False):
                entries.append((f"ext_btts_{'yes' if b else 'no'}_{'over' if over else 'under'}_{line}",f"BTTS {'yes' if b else 'no'} + {'over' if over else 'under'} {line}",lambda h,a,b=b,l=line,o=over:(min(h,a)>0)==b and (h+a>l)==o))
    for label,fn in (("home_clean_sheet",lambda h,a:a==0),("away_clean_sheet",lambda h,a:h==0),("home_win_to_nil",lambda h,a:h>a and a==0),("away_win_to_nil",lambda h,a:a>h and h==0),("odd_goals",lambda h,a:(h+a)%2==1),("home_win_by_2plus",lambda h,a:h-a>=2),("away_win_by_2plus",lambda h,a:a-h>=2)):
        entries.append(("ext_"+label,label.replace("_"," ").capitalize(),fn))
    for k,label,fn in (("1X","Home or draw",lambda h,a:h>=a),("X2","Away or draw",lambda h,a:a>=h),("12","Home or away",lambda h,a:h!=a)):
        for b in (True,False):
            entries.append((f"ext_dc_{k}_btts_{'yes' if b else 'no'}",label+" + BTTS "+("yes" if b else "no"),lambda h,a,b=b,fn=fn:fn(h,a) and (min(h,a)>0)==b))
    return entries
SCORE={k:(label,fn) for k,label,fn in score_specs()}

def score_markets(row):
    b=row.get("builder")
    if row.get("sport")!="football" or not b:return []
    mat=model.football_score_matrix(b["context"],b.get("calibration_power",1.0))
    return [model.binary(k,label,"Yes","No",sum(p for h,a,p in mat if fn(h,a))) for k,(label,fn) in SCORE.items()]

def stats_map(items):
    out={}
    if not isinstance(items,list):return out
    for x in items:
        if not isinstance(x,dict):continue
        k=x.get("name")
        if not isinstance(k,str) or not k:continue
        n=feed.parse_score(x.get("value",x.get("displayValue")))
        if n is not None and 0<=n<=100 and k not in out:out[k]=n
    return out
def value(stats,aliases):
    vals={stats[a] for a in aliases if a in stats}
    return next(iter(vals)) if len(vals)==1 else None
def id_of(e):return e["league"]+":"+str(e["id"])
def eligible(e):return e.get("sport")=="football" and e.get("league") in SOCCER and str(e.get("id","")).isdigit() and str(e.get("source","")).startswith("ESPN")

def parse_summary(e,data,now):
    """Match identity, final score and regulation status are all mandatory."""
    try:
        comp=data["header"]["competitions"][0]
        if str(comp["id"])!=str(e["id"]) or moment(comp["date"])!=moment(e["start"]):return None
        typ=comp["status"]["type"];detail=" ".join(str(typ.get(k,"")) for k in ("name","description","detail","shortDetail")).lower()
        if typ.get("state")!="post" or typ.get("completed") is not True or any(x in detail for x in ("extra time","aet","penalt","shootout","abandon","forfeit","cancel","suspend")):return None
        if moment(now)<=moment(e["start"]):return None
        parts={p["homeAway"]:p for p in comp["competitors"]}
        ids={s:str(parts[s]["team"]["id"]) for s in ("home","away")}
        if any(ids[s]!=str(e[s+"_id"]) for s in ids):return None
        if any(feed.parse_score(parts[s].get("score"))!=e[s+"_score"] for s in ids):return None
        stats={};players={};by_id={}
        for group in data.get("boxscore",{}).get("teams",[]):
            tid=str(group.get("team",{}).get("id"))
            if tid not in ids.values() or tid in by_id:continue
            by_id[tid]=stats_map(group.get("statistics"))
        for k,(aliases,_,_,_) in STATS.items():
            pair=[value(by_id.get(ids[s],{}),aliases) for s in ("home","away")]
            if None not in pair:stats[k]=pair
        if "target" in stats and "shots" in stats and any(t>s for t,s in zip(stats["target"],stats["shots"])):stats.pop("target")
        half=[]
        for side in ("home","away"):
            lines=parts[side].get("linescores",[])
            vals=[feed.parse_score(l.get("value",l.get("displayValue"))) for l in lines] if isinstance(lines,list) else []
            if len(vals)==2 and None not in vals and sum(vals)==e[side+"_score"]:half.append(vals[0])
        if len(half)==2:
            stats["half"]=half
            stats["second_half"]=[e["home_score"]-half[0],e["away_score"]-half[1]]
            stats["htft"]=[*half,e["home_score"],e["away_score"]]
        for group in data.get("rosters",[]):
            side=group.get("homeAway")
            if side not in ids or str(group.get("team",{}).get("id"))!=ids[side]:continue
            for p in group.get("roster",[]):
                if p.get("starter") is not True:continue
                athlete=p.get("athlete",{});pid=str(athlete.get("id",""))
                if not pid.isdigit():continue
                vals=stats_map(p.get("stats") or p.get("statistics"))
                checked={k:value(vals,aliases) for k,(aliases,_) in PLAYER.items()}
                checked={k:v for k,v in checked.items() if v is not None}
                if checked:players[pid]={"team":ids[side],"stats":checked}
        return {"id":str(e["id"]),"league":e["league"],"start":e["start"],"home_id":ids["home"],"away_id":ids["away"],"home_score":e["home_score"],"away_score":e["away_score"],"stats":stats,"players":players,"observed_at":now}
    except (ValueError,TypeError,KeyError,IndexError,AttributeError):return None

def matching(rows,e,now,kind):
    cutoff=min(moment(e["start"]),moment(now))-dt.timedelta(hours=6)
    return sorted([r for r in rows if r["league"]==e["league"] and cutoff-dt.timedelta(days=240)<=moment(r["start"])<=cutoff and kind in r["stats"]],key=lambda r:r["start"])
def stat_predictions(e,rows,now):
    """Empirical event frequencies: recent team attacks and opponent concessions,
    shrunken to league frequencies. Recent H2H is capped at 10% of evidence.
    Correlated home/away statistics are taken from observed pairs, not multiplied."""
    out=[]
    for kind,(_,label,totals,team_lines) in STATS.items():
        games=matching(rows,e,now,kind)
        home=[r for r in games if str(e["home_id"]) in (r["home_id"],r["away_id"])][-12:]
        away=[r for r in games if str(e["away_id"]) in (r["home_id"],r["away_id"])][-12:]
        if len(games)<20 or min(len(home),len(away))<5:continue
        h2h=[r for r in home if str(e["away_id"]) in (r["home_id"],r["away_id"])][-3:]
        def oriented(r,t):
            h,a=r["stats"][kind]
            return (h,a) if r["home_id"]==str(t) else (a,h)
        hp=[oriented(r,e["home_id"]) for r in home]
        ap=[tuple(reversed(oriented(r,e["away_id"]))) for r in away]
        prior=[r["stats"][kind] for r in games[-200:]]
        pair=[oriented(r,e["home_id"]) for r in h2h]
        def p(fn):
            avg=lambda xs:sum(fn(*v) for v in xs)/len(xs)
            base=(sum(fn(*v) for v in hp+ap)+8*avg(prior))/(len(hp)+len(ap)+8)
            return .9*base+.1*avg(pair) if pair else base
        ev={"home_n":len(home),"away_n":len(away),"league_n":len(games),"h2h_n":len(h2h)}
        def add(m):out.append({**m,"stat_kind":kind,"evidence":ev})
        for l in totals:add(model.binary(f"stat_{kind}_total_{l}",f"Total {label.lower()} {l}",f"Over {l}",f"Under {l}",p(lambda h,a:h+a>l),l))
        for side in ("home","away"):
            for l in team_lines:add(model.binary(f"stat_{kind}_{side}_{l}",f"{side.title()} {label.lower()} {l}",f"Over {l}",f"Under {l}",p(lambda h,a:(h if side=="home" else a)>l),l))
        if kind=="corners":
            for k,(title,fn) in CORNER_COMBOS.items():add(model.binary(k,title,"Yes","No",p(fn)))
        add(model.market(f"stat_{kind}_most",f"Most {label.lower()}",[(k,k.title(),p(lambda h,a,k=k:result(h,a)==k)) for k in ("home","draw","away")]))
    for kind,label in (("half","Half-time"),("second_half","Second-half"),("htft","Half-time / full-time")):
        games=matching(rows,e,now,kind)
        h=[r for r in games if str(e["home_id"]) in (r["home_id"],r["away_id"])][-12:]
        a=[r for r in games if str(e["away_id"]) in (r["home_id"],r["away_id"])][-12:]
        if len(games)<20 or min(len(h),len(a))<5:continue
        def oriented(r,t,reverse=False):
            pair=tuple(r["stats"][kind])
            return pair if (r["home_id"]==str(t))!=reverse else tuple(pair[i^1] for i in range(len(pair)))
        pairs=[oriented(r,e["home_id"]) for r in h]+[oriented(r,e["away_id"],True) for r in a]
        prior=[r["stats"][kind] for r in games[-200:]]
        ev={"home_n":len(h),"away_n":len(a),"league_n":len(games)}
        prob=lambda fn:(sum(fn(*v) for v in pairs)+8*sum(fn(*v) for v in prior)/len(prior))/(len(pairs)+8)
        if kind=="htft":
            out.append({**model.market("stat_htft_result",label,[(x+"_"+y,x.title()+" / "+y.title(),prob(lambda hh,ha,h,a,x=x,y=y:result(hh,ha)==x and result(h,a)==y)) for x in ("home","draw","away") for y in ("home","draw","away")]),"stat_kind":kind,"evidence":ev})
            continue
        out.append({**model.market(f"stat_{kind}_result",label+" result",[(k,k.title(),prob(lambda h,a,k=k:result(h,a)==k)) for k in ("home","draw","away")]),"stat_kind":kind,"evidence":ev})
        out.append({**model.binary(f"stat_{kind}_btts",label+" BTTS","Yes","No",prob(lambda h,a:min(h,a)>0)),"stat_kind":kind,"evidence":ev})
        for l in (.5,1.5,2.5):
            out.append({**model.binary(f"stat_{kind}_total_{l}",f"{label} goals {l}",f"Over {l}",f"Under {l}",prob(lambda h,a:h+a>l),l),"stat_kind":kind,"evidence":ev})
    return out

def player_value(stats,kind):
    if kind=="goal_or_assist":
        return int(stats["goal"]>0 or stats["assist"]>0) if "goal" in stats and "assist" in stats else None
    if kind=="target_2":return int(stats["target"]>=2) if "target" in stats else None
    return stats.get(kind)
def player_predictions(e,rows,now,lineup):
    if not lineup or lineup.get("status")!="reported_starting_elevens":return []
    cutoff=min(moment(e["start"]),moment(now))-dt.timedelta(hours=6)
    hist=sorted((r for r in rows if r["league"]==e["league"] and cutoff-dt.timedelta(days=180)<=moment(r["start"])<=cutoff),key=lambda r:r["start"])
    out=[]
    for side,players in lineup.get("starters",{}).items():
        if side not in ("home","away"):continue
        for player in players:
            pid=player["id"]
            for kind,label in [*( (k,v[1]) for k,v in PLAYER.items()),("goal_or_assist","To score or assist"),("target_2","2+ shots on target")]:
                samples=[player_value(r["players"][pid]["stats"],kind) for r in hist if pid in r["players"] and r["players"][pid]["team"]==str(e[side+"_id"])]
                samples=[v for v in samples if v is not None][-12:]
                if len(samples)<5:continue
                # Beta(1,1) smoothing, explicitly conditional on reported starter.
                p=(sum(v>0 for v in samples)+1)/(len(samples)+2)
                out.append({**model.binary("player_"+pid+"_"+kind,player["name"]+" · "+label,"Yes","No",p),"player_id":pid,"player_kind":kind,"player_team":str(e[side+"_id"]),"evidence":{"starts":len(samples)}})
    return out

def settlement_targets(ledger,now,days=30):
    """Retry exact archived finals even when absent from today's scoreboard."""
    out=[]
    for r in ledger.values():
        settled=r.get("settled")
        if not settled or r.get("superseded_by") or not eligible(r):continue
        age=moment(now)-moment(r["start"])
        if not dt.timedelta(0)<age<=dt.timedelta(days=days):continue
        if not any((m.get("stat_kind") or m.get("player_kind")) and m.get("actual") is None for m in r.get("expanded_markets",[])):continue
        # The certified result must match exact provider fixture and kickoff.
        if settled.get("result_key") not in (None,id_of(r)) or settled.get("result_start") not in (None,r["start"]):continue
        out.append({**r,"status":"final","home_score":settled["home"],"away_score":settled["away"]})
    return sorted(out,key=lambda r:r["start"],reverse=True)

def same_final(detail,e):
    return bool(detail and all(str(detail.get(k))==str(e.get(k)) for k in ("id","league","start","home_id","away_id","home_score","away_score")))

def missing_fields(e,detail):
    return sum(actual(m,{"settled":{"home":e["home_score"],"away":e["away_score"]}},detail) is None
               for m in e.get("expanded_markets",[]) if m.get("stat_kind") or m.get("player_kind"))

def collect(fixtures,history,cache,now,limit=72,reader=feed.request):
    """Round-robin coverage of recent team records; bounded, cache successful
    summaries and retry incomplete/failed summaries only after a day."""
    jobs={};queues={};settlement_jobs=set()
    # Fill minimum sample for an individual fixture before moving on. Use
    # already cached records from both teams and avoid re-requesting a shared game.
    future=sorted((e for e in fixtures if eligible(e) and moment(e["start"])>moment(now)),key=lambda e:e["start"])
    for e in future:
        for side in ("home","away"):
            tid=str(e[side+"_id"]);key=(e["league"],tid)
            if key not in queues:
                games={id_of(r):r for r in history if eligible(r) and r["league"]==e["league"] and tid in (str(r["home_id"]),str(r["away_id"])) and dt.timedelta(hours=6)<=moment(now)-moment(r["start"])<=dt.timedelta(days=240)}
                queues[key]=sorted(games.values(),key=lambda r:r["start"],reverse=True)[:12]
    for e in fixtures:
        if eligible(e) and model.valid(e) and moment(now)>moment(e["start"]):
            k=id_of(e);jobs[k]=e
            if e.get("expanded_markets"):
                settlement_jobs.add(k)
    def has_stats(k,e):
        prev=cache.get(k,{})
        detail=prev.get("data")
        if k in settlement_jobs:
            return same_final(detail,e) and missing_fields(e,detail)==0
        return same_final(detail,e) and bool(detail.get("stats"))
    def can_fetch(k,e):
        prev=cache.get(k,{})
        if prev.get("start")!=e["start"] or not prev.get("checked_at"):return True
        if k in settlement_jobs:
            if prev.get("data") and not same_final(prev["data"],e):return True
            return moment(now)-moment(prev["checked_at"])>=dt.timedelta(hours=1 if moment(now)-moment(e["start"])<dt.timedelta(days=2) else 24)
        return moment(now)-moment(prev["checked_at"])>=dt.timedelta(days=1)
    def fill(key,target):
        games=queues.get(key,[])
        count=sum(has_stats(id_of(r),r) or id_of(r) in jobs for r in games)
        for r in games:
            if count>=target:return
            k=id_of(r)
            if k not in jobs and not has_stats(k,r) and can_fetch(k,r):
                jobs[k]=r;count+=1
    for e in future:
        for side in ("home","away"):fill((e["league"],str(e[side+"_id"])),5)
        league=e["league"]
        existing=sum(bool(v.get("data") and v["data"].get("stats") and v["data"]["league"]==league and moment(now)-moment(v["data"]["start"])<=dt.timedelta(days=240)) for v in cache.values())
        count=existing+sum(r["league"]==league and not has_stats(k,r) for k,r in jobs.items())
        if count<20:
            candidates=sorted((r for r in history if eligible(r) and r["league"]==league and dt.timedelta(hours=6)<=moment(now)-moment(r["start"])<=dt.timedelta(days=240)),key=lambda r:r["start"],reverse=True)
            for r in candidates:
                if count>=20:break
                k=id_of(r)
                if k not in jobs and not has_stats(k,r) and can_fetch(k,r):jobs[k]=r;count+=1
    for target in (8,12):
        for e in future:
            for side in ("home","away"):fill((e["league"],str(e[side+"_id"])),target)
    todo=[(k,e) for k,e in jobs.items() if not has_stats(k,e) and can_fetch(k,e)]
    def fetch(item):
        k,e=item
        try:
            d=reader(f"{feed.BASE}/soccer/{e['league']}/summary?event={e['id']}")
            return k,e,parse_summary(e,d,now),False
        except Exception as exc:return k,e,None,any(f"HTTP {x}" in str(exc) for x in (401,403,429))
    requests=0
    with ThreadPoolExecutor(max_workers=4) as pool:
        for i in range(0,min(limit,len(todo)),4):
            group=todo[i:min(i+4,limit)]
            results=list(pool.map(fetch,group));requests+=len(group)
            for k,e,d,blocked in results:
                old=cache.get(k,{}).get("data")
                if d is None and same_final(old,e):cache[k]["checked_at"]=now
                else:
                    # Do not erase a verified stat merely because a later partial
                    # response omitted it. If the score/identity changed, do not merge.
                    if d is not None and same_final(old,e):
                        d["stats"]={**old.get("stats",{}),**d.get("stats",{})}
                        players=dict(old.get("players",{}))
                        for pid,new in d.get("players",{}).items():
                            prior=players.get(pid,{})
                            players[pid]={**new,"stats":{**(prior.get("stats",{}) if prior.get("team")==new["team"] else {}),**new["stats"]}}
                        d["players"]=players
                        if "target" in d["stats"] and "shots" in d["stats"] and any(t>s for t,s in zip(d["stats"]["target"],d["stats"]["shots"])):d["stats"].pop("target")
                    cache[k]={"start":e["start"],"checked_at":now,"data":d}
            if any(x[3] for x in results):break
    return {"requests":requests,"settlement_targets":len(settlement_jobs),"settlement_pending":sum(not has_stats(k,jobs[k]) for k in settlement_jobs),"cached":sum(bool(v.get("data")) for v in cache.values()),"stat_records":sum(bool((v.get("data") or {}).get("stats")) for v in cache.values())}

def actual(m,row,details):
    if m["id"] in SCORE and row.get("settled"):return "yes" if SCORE[m["id"]][1](row["settled"]["home"],row["settled"]["away"]) else "no"
    if not details or not row.get("settled"):return None
    if (details["home_score"],details["away_score"])!=(row["settled"]["home"],row["settled"]["away"]):return None
    if m.get("player_kind"):
        p=details.get("players",{}).get(m["player_id"],{})
        v=player_value(p.get("stats",{}),m["player_kind"])
        return ("yes" if v>0 else "no") if v is not None and p.get("team")==m["player_team"] else None
    pair=details["stats"].get(m.get("stat_kind"))
    if pair is None:return None
    if m["stat_kind"]=="htft":return result(*pair[:2])+"_"+result(*pair[2:])
    h,a=pair
    if m["id"] in CORNER_COMBOS:return "yes" if CORNER_COMBOS[m["id"]][1](h,a) else "no"
    if m["id"].endswith("_most") or m["id"].endswith("_result"):return result(h,a)
    if m["id"].endswith("_btts"):return "yes" if min(h,a)>0 else "no"
    line=m.get("line")
    if line is None:return None
    value=h if "_home_" in m["id"] else a if "_away_" in m["id"] else h+a
    return "yes" if value>line else "no"

def attach(row,cache,now,lineup=None):
    if row.get("sport")!="football":return
    existing=row.setdefault("expanded_markets",[])
    ids={m["id"] for m in existing}
    if not row.get("inactive") and not row.get("settled") and moment(now)<moment(row["start"]) and row.get("current_fixture_verified") is not False:
        records=[v["data"] for v in cache.values() if v.get("data")]
        for m in score_markets(row)+stat_predictions(row,records,now)+player_predictions(row,records,now,lineup):
            if m["id"] not in ids:
                existing.append({**m,"forecast_at":now,"method":"score-matrix" if m["id"] in SCORE else "historical-stat-research","research_only":True})
    detail=cache.get(id_of(row),{}).get("data")
    if detail and (detail["start"]!=row["start"] or str(row["home_id"])!=detail["home_id"] or str(row["away_id"])!=detail["away_id"]):detail=None
    for m in existing:
        if row.get("settled"):m["actual"]=actual(m,row,detail)

def score_replay():
    """Fixed-model held-forward replay of score-derived markets, offline CC0 archives."""
    from . import deep_history, archive, research
    events=[]
    for p in sorted(deep_history.CACHE.glob('*-2.json.gz')):
        if p.name[:7] in ("2023-24","2024-25","2025-26"):
            events.extend(research.to_event(r,"en.2",p.name[:7]) for r in archive.read(p,{})["matches"])
    metrics=defaultdict(list);n=0
    for e in sorted(events,key=lambda x:x["start"]):
        if e["season"]!="2025-26":continue
        c=model.context(e,research.eligible(e,events),model.PARAMS[0])
        if not c or min(c["home_matches"],c["away_matches"])<7:continue
        n+=1
        for m in score_markets({"sport":"football","builder":{"context":c}}):
            y=actual(m,{"settled":{"home":e["home_score"],"away":e["away_score"]}},None)
            top=max(m["outcomes"],key=lambda o:o["p"])
            metrics[m["id"]].append((model.brier(m,y),int(top["id"]==y),next(o["p"] for o in m["outcomes"] if o["id"]=="yes"),int(y=="yes")))
    return {"scope":"Championship 2025-26 held-forward, balanced fixed model, two-date embargo; no odds or promotion","matches":n,"markets":{k:{"n":len(v),"brier":sum(x[0] for x in v)/len(v),"accuracy":sum(x[1] for x in v)/len(v),"mean_yes":sum(x[2] for x in v)/len(v),"actual_yes":sum(x[3] for x in v)/len(v)} for k,v in metrics.items()}}

def observed(ledger):
    metrics=defaultdict(list)
    for r in ledger.values():
        for m in r.get("expanded_markets",[]):
            y=m.get("actual")
            if y is None:continue
            k="player_"+m["player_kind"] if m.get("player_kind") else m["id"]
            top=max(m["outcomes"],key=lambda o:o["p"])
            metrics[k].append((model.brier(m,y),int(top["id"]==y)))
    return {k:{"n":len(v),"brier":sum(x[0] for x in v)/len(v),"accuracy":sum(x[1] for x in v)/len(v)} for k,v in metrics.items()}

def replay(cache):
    """Chronological hold-forward evaluation, not a claim of calibration."""
    groups=defaultdict(list)
    for v in cache.values():
        if v.get("data"):groups[v["data"]["league"]].append(v["data"])
    rows=sorted((r for group in groups.values() for r in sorted(group,key=lambda r:r["start"])[-500:]),key=lambda r:r["start"])
    metrics=defaultdict(list);corner_bins=defaultdict(list)
    for i,e in enumerate(rows):
        if i<len(rows)*.6:continue
        for m in stat_predictions(e,rows[:i],e["start"]):
            y=actual(m,{"settled":{"home":e["home_score"],"away":e["away_score"]}},e)
            if y:
                top=max(m["outcomes"],key=lambda o:o["p"])
                metrics[m["id"]].append((model.brier(m,y),int(top["id"]==y)))
                if m["id"] in CORNER_COMBOS:
                    corner_bins[m["id"]].append(("yes",next(o["p"] for o in m["outcomes"] if o["id"]=="yes"),y=="yes"))
    from .evidence import summarize
    return {k:{"n":len(v),"brier":sum(x[0] for x in v)/len(v),"accuracy":sum(x[1] for x in v)/len(v),**({"confidence_bins":summarize(corner_bins[k])} if k in CORNER_COMBOS else {})} for k,v in metrics.items()}
