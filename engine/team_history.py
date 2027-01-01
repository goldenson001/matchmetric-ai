"""Bounded team-season history, strictly supplemental to locked forecasts."""
import datetime as dt
from concurrent.futures import ThreadPoolExecutor
from . import archive, feed
from .deep_history import CACHE as ENGLAND_CACHE
from .identity import family, moment, dedupe_finals

CACHE=ENGLAND_CACHE.parent/'team-display-v1'
HOURS=24
NHL_CODES={1:'NJD',2:'NYI',3:'NYR',4:'PHI',5:'PIT',6:'BOS',7:'BUF',8:'MTL',9:'OTT',10:'TOR',12:'CAR',13:'FLA',14:'TBL',15:'WSH',16:'CHI',17:'DET',18:'NSH',19:'STL',20:'CGY',21:'COL',22:'EDM',23:'VAN',24:'ANA',25:'DAL',26:'LAK',28:'SJS',29:'CBJ',30:'MIN',52:'WPG',53:'ARI',54:'VGK',55:'SEA',59:'UTA',68:'UTA'}

def endpoint(job):
    provider,category,league,team,season=job
    if provider=='nhl':
        return f'https://api-web.nhle.com/v1/club-schedule-season/{team}/{season}'
    return f'{feed.BASE}/{category}/{league}/teams/{team}/schedule'+(f'?season={season}' if season!='now' else '')

def schedule_score(value):
    if isinstance(value,dict):
        scores=[feed.parse_score(value[k]) for k in ('value','displayValue') if k in value]
        if not scores or None in scores or len(set(scores))!=1:return None
        return scores[0]
    return feed.parse_score(value)

def parse_espn(data,job):
    _,category,league,team,_=job
    definitions={x[2]:x for x in feed.LEAGUES}
    definition=definitions.get(league,('football','soccer','espn:all','Football') if league=='all' else None)
    if definition is None or not isinstance(data.get('events'),list):raise ValueError('unsupported schedule response')
    out=[]
    for event in data['events']:
        try:
            comp=event['competitions'][0]
            # Do not silently interpret scores of unfinished/extra-time games.
            participants=[{**x,'score':schedule_score(x.get('score'))} for x in comp['competitors']]
            if not any(str(x.get('team',{}).get('id'))==team for x in participants):continue
            updated={**event,'competitions':[{**comp,'competitors':participants}]}
            row=feed.parse_event(updated,definition)
            if row and row['status']=='final':
                out.append({**row,'source':'ESPN public team schedule','source_url':endpoint(job)})
        except (ValueError,TypeError,KeyError,IndexError):continue
    return out

def parse_nhl(data,job):
    if not isinstance(data.get('games'),list):raise ValueError('unsupported NHL response')
    out=[]
    for game in data['games']:
        try:
            if game['gameState'] not in ('OFF','FINAL') or game.get('gameType') not in (2,3) or game.get('gameScheduleState','OK')!='OK':continue
            h,a=game['homeTeam'],game['awayTeam']
            if job[3] not in (h.get('abbrev'),a.get('abbrev')):continue
            hs,ats=feed.parse_score(h.get('score')),feed.parse_score(a.get('score'))
            stamp=feed.iso_date(game['startTimeUTC'])
            if hs is None or ats is None or hs==ats or moment(stamp)>=dt.datetime.now(feed.UTC):continue
            def name(t):return (t['placeName']['default']+' '+t['commonName']['default']).strip()
            out.append({'id':str(game['id']),'league':'nhl:league','sport':'hockey','start':stamp,'status':'final','home':name(h),'away':name(a),'home_id':str(h['id']),'away_id':str(a['id']),'home_score':hs,'away_score':ats,'source':'NHL public club schedule','source_url':endpoint(job)})
        except (KeyError,TypeError,ValueError):continue
    return out

def path(job):return CACHE/('-'.join(job)+'.json.gz')
def read(job):return archive.read(path(job),{})
def fresh(job,now):
    data=read(job);stamp=data.get('checked_at')
    if not stamp:return False
    return (now-moment(stamp)).total_seconds()<HOURS*3600 if job[-1]=='now' or data.get('error') else (now-moment(stamp)).days<30

def jobs_for(matches,now):
    definitions={x[2]:x for x in feed.LEAGUES}
    jobs={}
    for m in matches:
        d=m.get('display_history') or m.get('context') or {}
        no_h2h=len(d.get('h2h',[]))<5 and d.get('h2h_status')!='first_meeting'
        league=family(m['league'])
        category=definitions.get(league,('','soccer','',''))[1] if league=='espn:all' else definitions.get(league,('','','',''))[1]
        if not category:continue
        for side in ('home','away'):
            lack=len(d.get(side+'_form',[]))<5
            if not lack and (not no_h2h or (side=='away' and len(d.get('h2h',[]))>=2)):continue
            ident=str(m.get(side+'_id',''))
            if not ident.isdigit():continue
            provider='espn';code='all' if league=='espn:all' else league
            if m['league']=='nhl:league':
                ident=NHL_CODES.get(int(ident),'')
                if not ident:continue
                provider='nhl'
            elif m['league']!=league or not str(m.get('source','')).startswith('ESPN'):continue
            # Explicitly fetch both season conventions; exact timestamps are checked later.
            seasons=['now']+[str(y) for y in range(now.year,now.year-(10 if no_h2h else 4),-1)]
            if provider=='nhl':
                seasons=['now']+[f'{y}{y+1}' for y in range(now.year-1,now.year-5,-1)]
            for i,season in enumerate(seasons):
                if not lack and i==0 and len(d.get('h2h',[]))>0:continue
                priority=(0 if lack else 1 if not d.get('h2h') else 2,len(d.get('h2h',[])),i,0 if side=='home' else 1)
                job=(provider,category,code,ident,season)
                jobs[job]=min(priority,jobs.get(job,priority))
    return sorted(jobs,key=lambda j:(jobs[j],j))

def collect(matches,now,limit=60):
    jobs=jobs_for(matches,now)
    todo=[j for j in jobs if not fresh(j,now)][:limit]
    def fetch(job):
        old=read(job)
        try:
            data=feed.request(endpoint(job))
            rows=(parse_nhl if job[0]=='nhl' else parse_espn)(data,job)
            # Never replace verified cached history with an unexpectedly empty response.
            if not rows and old.get('rows'):raise ValueError('empty refresh')
            archive.write(path(job),{'checked_at':now.isoformat(),'rows':rows},True)
            return len(rows),None
        except (RuntimeError,ValueError,TypeError,KeyError,OSError) as exc:
            # Cache unsuccessful queries briefly, preventing a repeated request storm.
            archive.write(path(job),{**old,'checked_at':now.isoformat(),'error':str(exc)[:120]},True)
            return 0,str(exc)[:120]
    with ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(fetch,todo))
    unique,integrity=load()
    return unique,{'version':2,'attempted':len(todo),'successful':sum(e is None for _,e in results),'failed':sum(e is not None for _,e in results),'rows':len(unique),'cache_shards':len(list(CACHE.glob('*.json.gz'))),'errors':[e for _,e in results if e][:10],**integrity}

def load():
    rows=[]
    for p in CACHE.glob('*.json.gz'):
        rows.extend(archive.read(p,{}).get('rows',[]))
    return dedupe_finals(rows)
