"""Exploratory Championship replay; not a model promotion or proof of profit."""
import datetime as dt
import hashlib,json
from collections import defaultdict
from engine import deep_history as D, archive, research as R, model as M, tickets,history_review
from engine.evidence import qualify,summarize
from statistics import mean
def main():
    events=[]
    for p in sorted(D.CACHE.glob('*-2.json.gz')):
     if p.name[:7] not in ('2023-24','2024-25','2025-26'):continue
     for row in archive.read(p,{})['matches']:
      events.append(R.to_event(row,'en.2',p.name[:7]))
    events.sort(key=lambda e:e['start'])
    allowed={'result','btts','dc_1X','dc_X2','dc_12','total_1.5','total_2.5','total_3.5'}
    def scores(season):
     for e in events:
      if e['season']!=season:continue
      prior=R.eligible(e,events)
      c=M.context(e,prior,M.PARAMS[0])
      if not c or min(c['home_matches'],c['away_matches'])<7:continue
      m=[x for x in M.football_markets(c) if x['id'] in allowed]
      yield e,prior,m
    bins=defaultdict(list)
    for e,prior,markets in scores('2024-25'):
     for m in markets:
      o=max(m['outcomes'],key=lambda x:x['p'])
      bins[m['id']].append((o['id'],o['p'],M.actual(m,*M.score(e))==o['id']))
    evidence={k:{'confidence_bins':summarize(v)} for k,v in bins.items()}
    days=defaultdict(list); reviewed=defaultdict(list);actuals={};n=0
    for e,prior,markets in scores('2025-26'):
     n+=1
     # Use only prior dated scores, explicitly excluding current match and same day.
     earlier=[x for x in events if x['start']<e['start'] and (D.moment(e['start'])-D.moment(x['start'])).days>=2]
     d=M.display_form(e,earlier,e['start'])
     row={**e,'markets':markets,'display_history':d}
     for m in markets:
      o=max(m['outcomes'],key=lambda x:x['p'])
      if m['id'].startswith('dc_') and o['id']!='yes':continue
      gate=qualify(evidence.get(m['id']),o['id'],o['p'])
      if not gate:continue
      leg={'event_key':e['key'],'home':e['home'],'away':e['away'],'sport':'football','market_id':m['id'],'outcome_id':o['id'],'p':o['p'],'qualification':gate}
      day=e['match_date'];days[day].append(leg);actuals[e['key'],m['id'],o['id']]=M.actual(m,*M.score(e))==o['id']
      reviewed[day]+=history_review.filter_legs([leg],[row])
    def replay(groups):
     ledger={}
     for day,legs in sorted(groups.items()):tickets.compose(legs,day,ledger,'standard',tickets.POLICIES['standard'],day)
     values=[(t['joint_estimate'],all(actuals[l['event_key'],l['market_id'],l['outcome_id']] for l in t['legs'])) for t in ledger.values()]
     return {'tickets':len(values),'wins':sum(y for p,y in values),'accuracy':round(mean(y for p,y in values),4) if values else None,'mean_probability':round(mean(p for p,y in values),4) if values else None}
    report={'development':'2024-25','holdout':'2025-26','eligible_matches':n,'baseline':replay(days),'reviewed':replay(reviewed),'baseline_candidates':sum(map(len,days.values())),'review_candidates':sum(map(len,reviewed.values())),'archive_hashes':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(D.CACHE.glob('*-2.json.gz')) if p.name[:7] in ('2023-24','2024-25','2025-26')},'method':'Fixed balanced model; separate development-season market bins; time-ordered rolling histories with two calendar-day purge. Championship only. No odds or ROI. Exploratory, not proof of superior accuracy.'}
    print(json.dumps(report,indent=2))

if __name__=="__main__":main()
