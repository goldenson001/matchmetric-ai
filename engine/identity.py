"""Conservative cross-provider identity. Different competitions never alias."""
import datetime as dt
import re, unicodedata
from collections import defaultdict

UTC=dt.timezone.utc
ALIASES={"nhl:league":"nhl","nba:league":"nba","of:en.1":"eng.1","of:en.2":"eng.2",
         "of:es.1":"esp.1","of:it.1":"ita.1","of:fr.1":"fra.1","of:nl.1":"ned.1","of:pt.1":"por.1"}
def family(league):return ALIASES.get(league,league)
def moment(s):
    if not isinstance(s,str):raise ValueError("Timestamp required")
    v=dt.datetime.fromisoformat(s.replace("Z","+00:00"))
    if v.tzinfo is None:raise ValueError("Timezone required")
    return v.astimezone(UTC)
def normalize(name):
    val=unicodedata.normalize("NFKD",str(name)).casefold()
    return "".join(c for c in val if c.isalnum())
def team(e,side):return normalize(e[side])
def signature(e):return (e["sport"],family(e["league"]),team(e,"home"),team(e,"away"))
def same_fixture(a,b,minutes=15):
    try:return (signature(a)==signature(b) and abs((moment(a["start"])-moment(b["start"])).total_seconds())<=minutes*60)
    except (ValueError,TypeError,KeyError):return False
def key(e):return e["league"]+":"+e["id"]
def dedupe_finals(rows):
    """Deduplicate independently reported same fixture; exclude conflicting scores."""
    groups=defaultdict(list); result=[]; duplicates=conflicts=0
    for e in sorted(rows,key=lambda x:(moment(x["start"]),key(x))):
        bucket=groups[signature(e)]
        near=next((x for x in bucket if same_fixture(x[0],e)),None)
        if near is None:bucket.append([e])
        else:near.append(e)
    for buckets in groups.values():
        for group in buckets:
            if len({(e["home_score"],e["away_score"]) for e in group})>1:
                conflicts+=len(group);continue
            duplicates+=len(group)-1
            # First-party league schedules preferred; deterministic stable selection.
            preferred=sorted(group,key=lambda e:(0 if e["league"].endswith(":league") else 1,key(e)))[0]
            result.append(preferred)
    return sorted(result,key=lambda e:(moment(e["start"]),key(e))),{"duplicate_results":duplicates,"conflicting_results":conflicts}
