"""Outcome- and confidence-band qualification; no pooled market shortcuts."""
from collections import defaultdict
from math import sqrt
def band(p):return str(max(0,min(9,int(p*10))))
def summarize(rows):
    by=defaultdict(list)
    for outcome,p,y in rows:by[outcome+":"+band(p)].append(int(y))
    return {k:{"n":len(v),"wins":sum(v),"observed":sum(v)/len(v)} for k,v in by.items()}
def qualify(evidence,outcome,p):
    """Conservative screening, not a statistical guarantee; no evidence = no leg."""
    key=outcome+":"+band(p); evidence=evidence or {}
    v=evidence.get("confidence_bins",{}).get(key,{})
    source="rolling_holdout"
    if v.get("n",0)<20:
        v=evidence.get("historical_confidence_bins",{}).get(key,{})
        source=evidence.get("historical_bin_sources",{}).get(key,evidence.get("historical_source","historical_research"))
    n=v.get("n",0); wins=v.get("wins",0)
    if type(n) is not int or type(wins) is not int or n<20 or not 0<=wins<=n:return None
    observed=wins/n; z=1.96;den=1+z*z/n
    lower=(observed+z*z/(2*n)-z*sqrt(observed*(1-observed)/n+z*z/(4*n*n)))/den
    if observed<p-.10 or lower<p-.20:return None
    return {"n":n,"wins":wins,"observed":observed,"wilson_lower":lower,"band":band(p),"source":source}
