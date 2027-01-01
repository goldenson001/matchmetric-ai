"""Pre-kickoff parlay evidence review; no retrospective probability changes."""
import datetime as dt
from .identity import normalize, moment
from .model import actual

def review(row,leg):
    d=row.get('display_history')
    if not d:return None
    h,a=normalize(row['home']),normalize(row['away'])
    cutoff=moment(row['start']).date()-dt.timedelta(days=1095)
    all_hh=d.get('h2h_all',d.get('h2h',[]))
    n=w=0
    for match in all_hh:
        if dt.date.fromisoformat(match['date'])<cutoff:continue
        mh,ma=normalize(match['home']),normalize(match['away'])
        # Use the same explicit club identities as the history extractor.
        from .deep_history import club
        if row['sport']=='football':mh,ma,h,a=club(match['home']),club(match['away']),club(row['home']),club(row['away'])
        if (mh,ma)==(h,a):hs,ats=match['home_score'],match['away_score']
        elif (mh,ma)==(a,h):hs,ats=match['away_score'],match['home_score']
        else:continue
        if leg['market_id']=='builder':
            from .builder import matches
            ok=matches(leg['components'],hs,ats)
        else:
            market=next((x for x in row['markets'] if x['id']==leg['market_id']),None)
            if market is None:continue
            ok=actual(market,hs,ats)==leg['outcome_id']
        n+=1;w+=bool(ok)
    status='verified' if all_hh else d.get('h2h_status','unresolved')
    complete=all(len(d.get(side+'_form',[]))>=5 for side in ('home','away'))
    return {'recent_form_complete':complete,'h2h_status':status,'verified_meetings':len(all_hh),'recent_h2h_n':n,'recent_h2h_hits':w,'recent_h2h_agreement':round(w/n,4) if n else None,'eligible':complete and status!='unresolved','policy':'history-review-v1; three-year H2H descriptive, not probability calibration'}
def filter_legs(options,rows):
    lookup={r['key']:r for r in rows}
    out=[]
    for leg in options:
        evidence=review(lookup.get(leg['event_key'],{}),leg)
        if evidence is not None:
            if not evidence['eligible']:continue
            leg={**leg,'history_review':evidence}
        out.append(leg)
    return out
def rank(leg):
    # Small samples remain neutral. Historical agreement breaks ties only;
    # selection confidence continues to come from out-of-sample validation.
    r=leg.get('history_review',{})
    n=r.get('recent_h2h_n',0)
    return (r.get('recent_h2h_hits',0)+2)/(n+4) if n>=2 else .5
