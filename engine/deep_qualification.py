"""Predeclared limited-history Championship replay; held-out bins only.

Use date precision (2-day lag) and a 35-day rolling input window to mirror
cold live leagues; separate 5–6 completed-match team cohort. No model promotion.
"""
import datetime as dt, hashlib, json
from collections import defaultdict
from . import deep_history as D, archive, historical as H, model as M
from .evidence import summarize,qualify
from . import tickets
from statistics import mean
def anchor(d):return dt.datetime.fromisoformat(d).replace(tzinfo=dt.timezone.utc)
def to_event(x,l,season):
    from .research import to_event as convert
    return convert(x,l,season)

PATH=D.ROOT/'site'/'data'/'championship-cold-replay.json'
CACHE=D.CACHE
def run():
    paths=sorted(CACHE.glob('*-2.json.gz'))[-3:]
    if len(paths)!=3:return {}
    years=[int(p.name[:4]) for p in paths]
    if years!=list(range(years[0],years[0]+3)):return {}
    hashes=[hashlib.sha256(p.read_bytes()).hexdigest() for p in paths]
    if PATH.exists():
        old=json.loads(PATH.read_text())
        if old.get('hashes')==hashes and old.get('model_version')==M.VERSION and old.get('method_version')==2:return old
    now=dt.datetime.now(dt.timezone.utc).date()
    # Entire latest completed season, chronological replay, baseline predeclared.
    events=[]
    for p in paths:
        season=p.name[:7]
        shard=archive.read(p,{})
        groups=defaultdict(list)
        for x in shard['matches']:groups[(x['match_date'],D.club(x['home']),D.club(x['away']))].append(x)
        for v in groups.values():
            if len({(x['home_score'],x['away_score']) for x in v})!=1:continue
            x=v[0]
            if dt.date.fromisoformat(x['match_date'])>=now-dt.timedelta(days=2):continue
            events.append(to_event(x,'en.2',season))
    events.sort(key=lambda e:e['match_date'])
    test=[e for e in events if e['season']==paths[-1].name[:7]]
    if len(test)<400:return {}
    def replay(season):
        vals=defaultdict(list);counts=defaultdict(int);rows=[]
        for e in events:
            if e['season']!=season:continue
            d=anchor(e['match_date'])
            prior=[x for x in events if d-dt.timedelta(days=35)<=anchor(x['match_date'])<=d-dt.timedelta(days=2)]
            c=M.context(e,prior,M.PARAMS[0])
            if not c:continue
            n=min(c['home_matches'],c['away_matches'])
            if n<5:continue
            cohort='5-6' if n<7 else '7+'
            counts[cohort]+=1
            for m in M.football_markets(c):
                if m['id'] not in {'result','btts','dc_1X','dc_X2','dc_12','total_1.5','total_2.5','total_3.5'}:continue
                o=max(m['outcomes'],key=lambda o:o['p'])
                y=M.actual(m,*M.score(e))==o['id']
                vals[cohort,m['id']].append((o['id'],o['p'],y))
                if not m['id'].startswith('dc_') or o['id']=='yes':rows.append((e,cohort,m,o,y))
        return {k:{'n':n,'markets':{m:{'confidence_bins':summarize(v)} for (c,m),v in vals.items() if c==k}} for k,n in counts.items()},rows
    dev,_=replay(paths[-2].name[:7]);cohorts,rows=replay(paths[-1].name[:7])
    byday=defaultdict(list);actuals={}
    for e,c,m,o,y in rows:
        if c!='5-6':continue
        gate=qualify(dev.get(c,{}).get('markets',{}).get(m['id']),o['id'],o['p'])
        if not gate:continue
        leg={'event_key':e['key'],'home':e['home'],'away':e['away'],'sport':'football','market_id':m['id'],'outcome_id':o['id'],'p':o['p'],'qualification':gate}
        byday[e['match_date']].append(leg);actuals[e['key'],m['id'],o['id']]=y
    ledger={}
    for d,legs in byday.items():tickets.compose(legs,d,ledger,'standard',tickets.POLICIES['standard'],d)
    by=defaultdict(list)
    for t in ledger.values():
        y=all(actuals[l['event_key'],l['market_id'],l['outcome_id']] for l in t['legs'])
        by[t['tier']].append((t['joint_estimate'],y))
    metrics={k:{'n':len(v),'wins':sum(y for p,y in v),'observed':mean(y for p,y in v),'estimated':mean(p for p,y in v)} for k,v in by.items()}
    report={'schema':1,'model_version':M.VERSION,'model':'balanced','power':1.0,'league':'eng.2','source':'OpenFootball England public-domain archive','season':paths[-1].name[:7],
            'test_last_date':max(e['match_date'] for e in test),'hashes':hashes,'test_input':len(test),'method_version':2,'cohorts':cohorts,'ticket_test':metrics,'ticket_development_season':paths[-2].name[:7],
            'method':'Date-only chronological replay, 35-day rolling prior, two-calendar-day purge, baseline model fixed in advance, separate 5–6 and 7+ team history bins. No odds or ROI.'}
    archive.write(PATH,report)
    return report
def evidence(row,report,now):
    if not report or row.get('league')!='eng.2' or row.get('model')!=report.get('model') or row.get('calibration_power',1)!=report.get('power') or report.get('model_version')!=M.VERSION:return None
    age=(dt.datetime.fromisoformat(now).date()-dt.date.fromisoformat(report['test_last_date'])).days
    if not 2<=age<=730:return None
    n=min(row['context']['home_matches'],row['context']['away_matches'])
    if n<5:return None
    # Require meaningful independent ticket-level validation before using cold evidence.
    allowed=[k for k,v in report.get('ticket_test',{}).items() if v['n']>=20 and v['observed']>=v['estimated']-.10]
    if n<7 and not allowed:return None
    cohort='5-6' if n<7 else '7+'
    return {**report.get('cohorts',{}).get(cohort,{}),'source':report['source']+' '+report['season']+' · '+cohort+' prior team games','as_of':now,'cohort':cohort,'allowed_tiers':allowed}
if __name__=='__main__':
    r=run();print(json.dumps({k:v if k!='cohorts' else {c:x['n'] for c,x in v.items()} for k,v in r.items()}))
