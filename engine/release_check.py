"""Fail-closed integrity check before publishing new dashboard or archive data."""
import gzip,json,math,subprocess,datetime as dt
from pathlib import Path
from .identity import moment
from .model import actual
from .builder import matches
from .archive import load
from . import expanded,tickets as ticket_policy,corner_tickets

def probabilities(row):
    return {m['id']:tuple((o['id'],o['p']) for o in m['outcomes']) for m in row['markets']}

def extra_frozen(row):
    return {m['id']:{k:v for k,v in m.items() if k!='actual'} for m in row.get('expanded_markets',[])}
def extra_preserved(old,new):
    a,b=extra_frozen(old),extra_frozen(new)
    return all(k in b and v==b[k] for k,v in a.items())
def errors(ledger,tickets,dashboard,previous=None,stat_cache=None):
    failures=[]
    def require(ok,label):
        if not ok:failures.append(label)
    for key,r in ledger.items():
        try:
            require(moment(r['forecast_at'])<moment(r['start']),key+': late forecast')
            if r.get('settled',{}).get('result_start'):require(moment(r['forecast_at'])<moment(r['settled']['result_start']),key+': late revised kickoff')
            require(len({m['id'] for m in r['markets']})==len(r['markets']),key+': duplicated market')
            for m in r['markets']:
                outcomes=m['outcomes'];p=[o['p'] for o in outcomes]
                require(bool(p) and len({o['id'] for o in outcomes})==len(p) and all(type(v) in (float,int) and math.isfinite(v) and 0<=v<=1 for v in p) and abs(sum(p)-1)<.0001,key+': invalid probability '+m['id'])
                if r.get('settled'):
                    y=actual(m,r['settled']['home'],r['settled']['away'])
                    require(m.get('actual')==(y if y in {o['id'] for o in outcomes} else None),key+': settlement mismatch '+m['id'])
            live=r.get('live_observations',[])
            require(len(live)<=48,key+': too many live observations')
            require(all(moment(v['observed_at'])>=moment(r['start']) and type(v['home']) is int and type(v['away']) is int and min(v['home'],v['away'])>=0 for v in live),key+': invalid live observation')
            require(all(moment(a['observed_at'])<moment(b['observed_at']) for a,b in zip(live,live[1:])),key+': live observation time order')
            ht=r.get("halftime_shadow")
            if ht:
                from .live_research import forecast as ht_forecast
                source=next((v for v in live if v.get("observed_at")==ht.get("observed_at")),None)
                pristine={k:v for k,v in r.items() if k not in ("settled","inactive","superseded_by")}
                require(source is not None and ht_forecast(pristine,source)==ht,key+": invalid halftime shadow")
            shadow=r.get('challenger')
            if shadow:
                require(moment(shadow['forecast_at'])==moment(r['forecast_at']) and moment(shadow['history_cutoff'])<=moment(shadow['forecast_at'])-dt.timedelta(hours=6),key+': invalid challenger timestamp')
                require(all(type(shadow[k]) in (int,float) and math.isfinite(shadow[k]) and 0<=shadow[k]<=1 for k in ('home_p','away_p')) and abs(shadow['home_p']+shadow['away_p']-1)<.00001,key+': invalid challenger probability')
            extra=r.get('expanded_markets',[])
            require(len({m['id'] for m in extra})==len(extra),key+': duplicate supplemental markets')
            for m in extra:
                p=[o['p'] for o in m['outcomes']]
                require(moment(m['forecast_at'])<moment(r['start']),key+': late supplemental market')
                require(bool(p) and len({o['id'] for o in m['outcomes']})==len(p) and all(type(v) in (float,int) and math.isfinite(v) and 0<=v<=1 for v in p) and abs(sum(p)-1)<.0001,key+': invalid supplemental distribution '+m['id'])
                require(m.get('actual') is None or m['actual'] in {o['id'] for o in m['outcomes']},key+': invalid supplemental settlement')
                if r.get('settled') and m['id'] in expanded.SCORE:require(m.get('actual')==expanded.actual(m,r,None),key+': supplemental score settlement mismatch')
            if stat_cache is not None and r.get('settled'):
                detail=(stat_cache.get(expanded.id_of(r)) or {}).get('data')
                if detail and (detail.get('start')!=r['start'] or str(r.get('home_id'))!=detail.get('home_id') or str(r.get('away_id'))!=detail.get('away_id')):detail=None
                for m in extra:
                    if m.get('stat_kind') or m.get('player_kind'):
                        require(m.get('actual')==expanded.actual(m,r,detail),key+': statistical settlement mismatch '+m['id'])
            b=r.get('builder')
            if b:
                require(moment(b['forecast_at'])<moment(r['start']),key+': late builder')
                for c in b['combinations']:
                    require(type(c['p']) in (float,int) and 0<=c['p']<=1,key+': invalid builder probability')
                    if r.get('settled'):require(c.get('actual')==matches(c['components'],r['settled']['home'],r['settled']['away']),key+': builder settlement mismatch')
        except (KeyError,ValueError,TypeError) as e:failures.append(key+': malformed forecast '+type(e).__name__)
    for key,t in tickets.items():
        try:
            ids=[l['event_key'] for l in t['legs']];require(len(ids)>=2 and len(ids)==len(set(ids)),key+': duplicated/insufficient legs')
            product=math.prod(l['p'] for l in t['legs']);require(abs(t['joint_estimate']-product)<.00001,key+': joint probability mismatch')
            if t.get('minimum_quoted_decimal') is not None:
                quote=[l.get('quote') for l in t['legs']]
                require(t['minimum_quoted_decimal']==2.0,key+': wrong price floor')
                require(all(q and q.get('provider') in ticket_policy.verified_quotes(l,t['generated_at']) for q,l in zip(quote,t['legs'])),key+': missing or stale quote')
                if all(quote):
                    price=math.prod(q['decimal'] for q in quote)
                    require(len({q['provider'] for q in quote})==1 and price>=2.0 and abs(t['quoted_combined_decimal']-round(price,3))<1e-8,key+': invalid quoted total')
            if t.get('policy_version')=='adaptive-target-v1':
                require(2<=len(ids)<=ticket_policy.MAX_ADAPTIVE_LEGS,key+': adaptive leg count')
                require(t['target_min']<=product<t['target_max'] or product==1==t['target_max'],key+': adaptive risk band mismatch')
                require(all(l['p']>=t['min_leg_probability'] for l in t['legs']),key+': adaptive leg floor')
                seen=set()
                for l in t['legs']:
                    participants=ticket_policy.participants(l)
                    require(not seen&participants,key+': repeated participant')
                    seen.update(participants)
                if t.get('quoted_combined_decimal') is not None:
                    quote=[l.get('quote') for l in t['legs']]
                    require(all(q and q.get('provider') in ticket_policy.verified_quotes(l,t['generated_at']) for q,l in zip(quote,t['legs'])),key+': invalid adaptive quote')
                    if all(quote):
                        require(len({q['provider'] for q in quote})==1 and abs(t['quoted_combined_decimal']-round(math.prod(q['decimal'] for q in quote),3))<1e-8,key+': adaptive price mismatch')
            if t.get('kind')==corner_tickets.KIND:
                seen=set()
                for l in t['legs']:
                    ps=ticket_policy.participants(l)
                    require(not seen&ps,key+': repeated corner participant');seen.update(ps)
                    require(l['p']>=corner_tickets.MIN_P and l.get('qualification',{}).get('n',0)>=20,key+': missing corner qualification')
            leg_results=[];void=False
            for l in t['legs']:
                r=ledger[l['event_key']];require(moment(t['generated_at'])<moment(r['start']),key+': late ticket')
                extra=next((m for m in r.get('expanded_markets',[]) if m['id']==l['market_id']),None)
                if t.get('kind')==corner_tickets.KIND:
                    require(l['market_id'] in expanded.CORNER_COMBOS and extra is not None and l['outcome_id']=='yes',key+': invalid corner leg')
                    require(corner_tickets.MIN_LEGS<=len(ids)<=corner_tickets.MAX_LEGS and t.get('quoted_combined_decimal') is None and t.get('research_only') is True,key+': invalid corner ticket')
                    if extra:require(moment(extra['forecast_at'])<=moment(t['generated_at']),key+': corner forecast after ticket')
                choices=(r.get('builder') or {}).get('combinations',[]) if l['market_id']=='builder' else extra['outcomes'] if extra else next(m['outcomes'] for m in r['markets'] if m['id']==l['market_id'])
                o=next(c for c in choices if c['id']==l['outcome_id']);require(abs(o['p']-l['p'])<.00001,key+': selection probability changed')
                void=void or bool(r.get('superseded_by') or (r.get('inactive') and not r.get('settled')))
                if r.get('settled'):
                    h,a=r['settled']['home'],r['settled']['away']
                    if l['market_id']=='builder':leg_results.append(matches(o['components'],h,a))
                    elif extra:
                        if extra.get('actual') is not None:leg_results.append(extra['actual']==l['outcome_id'])
                    else:leg_results.append(actual(next(m for m in r['markets'] if m['id']==l['market_id']),h,a)==l['outcome_id'])
            if t.get('status')!='void':
                expected='void' if void else 'lost' if False in leg_results else 'won' if len(leg_results)==len(ids) else 'pending'
                require(t.get('status')==expected,key+': ticket settlement mismatch')
        except (KeyError,ValueError,TypeError,StopIteration) as e:failures.append(key+': malformed ticket '+type(e).__name__)
    rows=dashboard.get('matches',[]);require(len({r['key'] for r in rows})==len(rows),'duplicated dashboard matches')
    for r in rows:require(r['key'] in ledger and probabilities(r)==probabilities(ledger[r['key']]),r['key']+': dashboard not frozen ledger')
    for r in rows:require(r['key'] in ledger and r.get('expanded_markets',[])==ledger[r['key']].get('expanded_markets',[]),r['key']+': supplemental dashboard mismatch')
    if previous and previous.get('date')==dashboard.get('date') and previous.get('status')!='initializing' and previous.get('matches'):
        require([r['key'] for r in rows[:len(previous['matches'])]]==[r['key'] for r in previous['matches']],'same-day edition removed or reordered frozen forecasts')
        before={r['key']:probabilities(r) for r in previous['matches']}
        old_rows={r['key']:r for r in previous['matches']}
        for r in rows:
            if r['key'] in before:require(probabilities(r)==before[r['key']] and extra_preserved(old_rows[r['key']],r),r['key']+': original forecast changed')
            else:require(moment(r['forecast_at'])<moment(r['start']),r['key']+': late addition after kickoff')
    for name in ('parlays','builder_parlays','btts_win_parlays','corner_parlays'):
        for t in dashboard.get(name,[]):
            if t.get('legs'):require(any(t==v for v in tickets.values()),name+': visible ticket not identical to ledger')
    alerts=dashboard.get('notifications',[])
    try:
        require(len(alerts)<=180 and len({e['id'] for e in alerts})==len(alerts),'invalid notification count or duplicate ID')
        require(all(moment(e['observed_at'])<=moment(dashboard['generated_at']) for e in alerts),'future notification')
    except (TypeError,KeyError,ValueError):failures.append('malformed notification')
    return failures

def main():
    root=Path(__file__).resolve().parents[1];state=root/'state';public=root/'site'/'data';ledger,tickets=load(state)
    dashboard=json.loads((public/'dashboard.json').read_text());previous=None
    try:previous=json.loads(subprocess.check_output(['git','show','HEAD:site/data/dashboard.json'],cwd=root,stderr=subprocess.DEVNULL))
    except (subprocess.CalledProcessError,FileNotFoundError,ValueError):pass
    from .archive import read
    stat_cache=read(state/"expanded-stat-cache.json.gz",{})
    problems=errors(ledger,tickets,dashboard,previous,stat_cache)
    # Compare immutable forecast probabilities of every previous archive shard, not merely current day.
    try:
        paths=subprocess.check_output(['git','ls-tree','-r','--name-only','HEAD','state/archive'],cwd=root,stderr=subprocess.DEVNULL).decode().splitlines()
    except (subprocess.CalledProcessError,FileNotFoundError):paths=[]
    for path in paths:
        if not path.endswith('.json.gz'):continue
        old=json.loads(gzip.decompress(subprocess.check_output(['git','show','HEAD:'+path],cwd=root)))
        for key,row in old['matches'].items():
            if key not in ledger or (probabilities(row)!=probabilities(ledger[key]) or not extra_preserved(row,ledger[key]) or row.get('challenger')!=ledger[key].get('challenger') or (row.get('halftime_shadow') is not None and row.get('halftime_shadow')!=ledger[key].get('halftime_shadow')) or ledger[key].get('live_observations',[])[:len(row.get('live_observations',[]))]!=row.get('live_observations',[])):problems.append(key+': archived forecast removed or changed')
        for key,t in old['parlays'].items():
            if key not in tickets or t['legs']!=tickets[key]['legs']:problems.append(key+': archived ticket removed or changed')
    try:
        index=json.loads((public/'archive/index.json').read_text())
        public_matches={};public_tickets=[]
        for entry in index['days']:
            shard=read(public/'archive'/(entry['date']+'.json.gz'),{})
            if shard.get('date')!=entry['date'] or len(shard.get('matches',[]))!=entry['matches'] or len(shard.get('parlays',[]))!=entry['parlays']:problems.append('public archive index mismatch '+entry['date'])
            for row in shard['matches']:
                if row['key'] in public_matches:problems.append('duplicate public archive forecast '+row['key'])
                public_matches[row['key']]=row
            public_tickets.extend(shard['parlays'])
        if public_matches!=ledger:problems.append('public forecast archive differs from ledger')
        if sorted(json.dumps(t,sort_keys=True) for t in public_tickets)!=sorted(json.dumps(t,sort_keys=True) for t in tickets.values()):problems.append('public ticket archive differs from ledger')
    except (KeyError,ValueError,TypeError,OSError) as exc:problems.append('public archive verification failed: '+type(exc).__name__)
    print('Release check:',len(ledger),'forecasts;',len(tickets),'tickets;',len(problems),'integrity failures')
    if problems:raise SystemExit('\n'.join(problems[:30]))
if __name__=='__main__':main()
