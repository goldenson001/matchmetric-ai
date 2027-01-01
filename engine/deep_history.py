"""Public-domain date-only history for display, never synthetic kickoff/training rows."""
import datetime as dt
import json
from pathlib import Path
from . import archive, historical
from .identity import normalize, moment
from .model import display_form, valid
from .feed import request, TZ

ROOT=Path(__file__).resolve().parents[1]
CACHE=ROOT/'state'/'research'/'england-display'
# Explicit aliases only: no fuzzy matching or women's/reserve conflation.
ALIASES={'millwallfc':'millwall','wolverhamptonwanderersfc':'wolverhamptonwanderers','wolves':'wolverhamptonwanderers'}
def club(name):
    k=normalize(name)
    return ALIASES.get(k,k[:-2] if k.endswith('fc') and len(k)>5 else k)

def parse(data, season, division):
    if not isinstance(data,dict) or not isinstance(data.get('matches'),list):raise ValueError('missing matches')
    year=int(season[:4]);out=[]
    for m in data['matches']:
        try:
            date=dt.date.fromisoformat(m['date'])
            h,a=m['team1'],m['team2'];score=m['score']
            s=score.get('ft') if isinstance(score,dict) else score
            if not (dt.date(year,7,1)<=date<dt.date(year+1,7,1) and isinstance(h,str) and isinstance(a,str) and club(h)!=club(a) and isinstance(s,list) and len(s)==2 and all(type(v) is int and 0<=v<=30 for v in s)):continue
            out.append({'match_date':date.isoformat(),'home':h,'away':a,'home_score':s[0],'away_score':s[1]})
        except (KeyError,TypeError,ValueError):continue
    if len(out)<100:raise ValueError('incomplete archive')
    return {'matches':out,'league':'eng.'+str(division),'source':'OpenFootball England (public domain)','source_url':url(season,division)}
def url(season,division):
    return 'https://openfootball.github.io/england/'+season+'_'+{1:'1-premierleague',2:'2-championship',3:'3-league1',4:'4-league2'}[division]+'.json'

def collect(limit=12):
    CACHE.mkdir(parents=True,exist_ok=True)
    # First cover Championship long-term gaps, then other divisions.
    jobs=[(y,2) for y in [2017,2014,2012,2025,2024,2023,2022,2021,2020,2019,2018,2016,2015,2013,2011,2010]]+[(y,d) for y in range(2025,2015,-1) for d in (1,3,4)]
    attempted=0;errors=[]
    for y,d in jobs:
        s=f'{y}-{str(y+1)[-2:]}';p=CACHE/f'{s}-{d}.json.gz'
        if p.exists():continue
        if attempted>=limit:break
        attempted+=1
        try:archive.write(p,parse(request(url(s,d)),s,d),True)
        except Exception as exc:
            errors.append(f'{s}/{d}: {str(exc)[:100]}')
            if 'HTTP 403' in str(exc) or 'HTTP 429' in str(exc):break
    return {'attempted':attempted,'errors':errors,'shards':len(list(CACHE.glob('*.json.gz')))}

def load():
    rows=[]
    for p in list(historical.STATE.glob('*/*.json.gz'))+list(CACHE.glob('*.json.gz')):
        d=archive.read(p,{})
        league=historical.LEAGUES.get(d.get('league'),(d.get('league'),))[0]
        if not league:continue
        for r in d.get('matches',[]):rows.append({**r,'league':league,'source':d.get('source'),'source_url':d.get('source_url')})
    # Individual verified facts from independent match reports; not a bulk copy.
    rows.extend(json.loads((ROOT/'engine'/'verified_history.json').read_text()))
    return rows

def supplement(e,history,records,as_of):
    base=display_form(e,history,as_of)
    if e['sport']!='football':return base
    cutoff=min(moment(e['start']),moment(as_of))-dt.timedelta(hours=6)
    # Date-only archives: exclude the entire cutoff day (no invented time).
    date=cutoff.astimezone(TZ).date().isoformat()
    region=e['league'].split('.')[0]
    if e['league'].startswith('of:'):region={'en':'eng','es':'esp','it':'ita','fr':'fra','nl':'ned','pt':'por','be':'bel'}.get(e['league'][3:].split('.')[0],region)
    if e['league'].startswith('ol:'):region='ol:bl'
    def permitted(l):return l.startswith(region+'.') or (region=='ol:bl' and l.startswith(region))
    h,a=club(e['home']),club(e['away']);groups={}
    def add(r):
        k=(r['match_date'],club(r['home']),club(r['away']))
        if not ({h,a}&set(k[1:])):return
        groups.setdefault(k,[]).append(r)
    for r in records:
        if r['match_date']<date and permitted(r['league']):add(r)
    for x in history:
        if x.get('sport')=='football' and valid(x) and permitted(x['league']) and moment(x['start'])<=cutoff:
            add({**x,'match_date':moment(x['start']).astimezone(TZ).date().isoformat()})
    rows=[v[-1] for v in groups.values() if len({(x['home_score'],x['away_score']) for x in v})==1]
    rows.sort(key=lambda r:r['match_date'])
    def form(t):
        out=[]
        for r in rows:
            if t==club(r['home']):o,f,g=r['away'],r['home_score'],r['away_score']
            elif t==club(r['away']):o,f,g=r['home'],r['away_score'],r['home_score']
            else:continue
            out.append({'date':r['match_date'],'opponent':o,'for':f,'against':g,'source':r.get('source'),'source_url':r.get('source_url')})
        return out[-5:]
    hh=[{'date':r['match_date'],'home':r['home'],'away':r['away'],'home_score':r['home_score'],'away_score':r['away_score'],'source':r.get('source'),'source_url':r.get('source_url')} for r in rows if {club(r['home']),club(r['away'])}=={h,a}][-5:]
    return {'home_form':form(h),'away_form':form(a),'h2h':hh}
