"""CC0 historical corpus, separated from live fixtures/settlement.
Date-only records stay date-only. Pinned upstream, bounded immutable season shards.
"""
import argparse, datetime as dt, hashlib, json, urllib.request, urllib.error
from collections import Counter
from pathlib import Path
from . import archive
from .identity import normalize

ROOT=Path(__file__).resolve().parents[1]
STATE=ROOT/"state"/"research"/"openfootball"
REF="d2e7f3a19cc33c927bc094a6206e6251475cfa20"
REPO="https://github.com/openfootball/football.json"
RAW="https://raw.githubusercontent.com/openfootball/football.json"
LEAGUES={"en.1":("eng.1","Premier League","Europe/London"),"en.2":("eng.2","Championship","Europe/London"),
 "de.1":("ol:bl1","Bundesliga","Europe/Berlin"),"de.2":("ol:bl2","2. Bundesliga","Europe/Berlin"),
 "de.3":("ol:bl3","3. Liga","Europe/Berlin"),"es.1":("esp.1","La Liga","Europe/Madrid"),
 "es.2":("of:es.2","Segunda División","Europe/Madrid"),"it.1":("ita.1","Serie A","Europe/Rome"),
 "it.2":("of:it.2","Serie B","Europe/Rome"),"fr.1":("fra.1","Ligue 1","Europe/Paris"),
 "fr.2":("of:fr.2","Ligue 2","Europe/Paris"),"nl.1":("ned.1","Eredivisie","Europe/Amsterdam"),
 "pt.1":("por.1","Primeira Liga","Europe/Lisbon"),"be.1":("bel.1","Belgian Pro League","Europe/Brussels")}
SEASONS=[f"{year}-{str(year+1)[-2:]}" for year in range(2010,2026)]
MAX_BYTES=2_000_000
def source_path(season,league):return f"{season}/{league}.json"
def parse(raw,season,league):
    if league not in LEAGUES or season not in SEASONS:raise ValueError("outside historical allowlist")
    data=json.loads(raw)
    if not isinstance(data,dict) or not isinstance(data.get("matches"),list):raise ValueError("invalid results payload")
    start=int(season[:4]); lo=dt.date(start,7,1); hi=dt.date(start+1,7,1)
    groups={}; bad=0; duplicates=0; conflicts=set()
    for m in data["matches"]:
        try:
            d=dt.date.fromisoformat(m["date"]);h=m["team1"].strip();a=m["team2"].strip();s=m["score"]["ft"]
            if not (lo<=d<hi and h and a and normalize(h)!=normalize(a) and isinstance(s,list) and len(s)==2 and all(type(v) is int and 0<=v<=30 for v in s)):raise ValueError()
            k=(d.isoformat(),normalize(h),normalize(a))
            rec={"match_date":d.isoformat(),"home":h,"away":a,"home_score":s[0],"away_score":s[1]}
            # Preserve source clock only if explicit and parseable; no timezone inference here.
            if isinstance(m.get("time"),str):
                try:rec["source_local_time"]=dt.time.fromisoformat(m["time"]).isoformat()
                except ValueError:pass
            if k in groups:
                if (groups[k]["home_score"],groups[k]["away_score"])!=(s[0],s[1]):conflicts.add(k)
                else:duplicates+=1
            else:groups[k]=rec
        except (ValueError,TypeError,KeyError,AttributeError):bad+=1
    rows=[groups[k] for k in sorted(groups) if k not in conflicts]
    if len(rows)<100:raise ValueError("insufficient valid final records for season shard")
    return {"schema":1,"source":"OpenFootball","license":"CC0-1.0","source_ref":REF,
            "source_url":f"{REPO}/blob/{REF}/{source_path(season,league)}","source_sha256":hashlib.sha256(raw).hexdigest(),
            "league":league,"season":season,"raw_records":len(data["matches"]),"rejected":bad,
            "duplicates":duplicates,"conflicting_fixtures":len(conflicts),"matches":rows}
def fetch(season,league):
    url=f"{RAW}/{REF}/{source_path(season,league)}"
    req=urllib.request.Request(url,headers={"User-Agent":"MatchMetricAI research backfill","Accept":"application/json"})
    with urllib.request.urlopen(req,timeout=12) as res:
        raw=res.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise ValueError("size limit")
        return raw
def run(state=STATE,limit=12,seed=None,network=True):
    state=Path(state);state.mkdir(parents=True,exist_ok=True)
    # Bootstrap is an explicitly verified, pinned archive shipped with the code.
    # Materialize it once; never overwrite existing validated season shards.
    for shard in archive.read(state.parent/"bootstrap.json.gz",[]):
        l=shard.get("league");s=shard.get("season")
        if l not in LEAGUES or s not in SEASONS or shard.get("source_ref")!=REF or shard.get("license")!="CC0-1.0":raise ValueError("invalid bootstrap provenance")
        if len(shard.get("matches",[]))<100:raise ValueError("invalid bootstrap shard")
        path=state/l/(s+".json.gz")
        if not path.exists():archive.write(path,shard,True)
    jobs=[(s,l) for s in reversed(SEASONS) for l in LEAGUES]
    attempts=0;imported=0;errors={}
    missing=archive.read(state/"unavailable.json.gz",{})
    for s,l in jobs:
        path=state/l/(s+".json.gz");k=f"{s}/{l}"
        if path.exists():continue
        if attempts>=limit:break
        local=Path(seed)/source_path(s,l) if seed else None
        if (not local or not local.exists()) and (not network or k in missing):continue
        attempts+=1
        try:
            raw=local.read_bytes() if local and local.exists() else fetch(s,l)
            if len(raw)>MAX_BYTES:raise ValueError("size limit")
            shard=parse(raw,s,l)
            archive.write(path,shard,True);imported+=1
        except urllib.error.HTTPError as ex:
            if ex.code==404:missing[k]="not present at pinned commit"
            else:errors[k]="HTTP "+str(ex.code)
            if ex.code in (403,429):break
        except (ValueError,KeyError,TypeError) as ex:
            errors[k]=type(ex).__name__;missing[k]="invalid or insufficient completed records at pinned commit"
        except OSError as ex:errors[k]=type(ex).__name__
    archive.write(state/"unavailable.json.gz",missing,True)
    shards=[archive.read(p,{}) for p in state.glob("*/*.json.gz")]
    counts=Counter()
    for x in shards:counts[x["league"]]+=len(x["matches"])
    return {"source":"OpenFootball","license":"CC0-1.0","source_ref":REF,
            "matches":sum(counts.values()),"shards":len(shards),"target_shards":len(jobs),
            "competitions":dict(sorted(counts.items())),"known_unavailable":len(missing),"new_shards":imported,
            "requests_attempted":attempts,"errors":errors,"first_date":min((r["match_date"] for x in shards for r in x["matches"]),default=None),
            "last_date":max((r["match_date"] for x in shards for r in x["matches"]),default=None)}
def main():
    p=argparse.ArgumentParser();p.add_argument("--limit",type=int,default=12);p.add_argument("--seed-dir");p.add_argument("--offline",action="store_true");a=p.parse_args()
    result=run(limit=max(0,min(a.limit,140)),seed=a.seed_dir,network=not a.offline)
    archive.write(ROOT/"site"/"data"/"historical.json",result);print(json.dumps(result))
if __name__=="__main__":main()
