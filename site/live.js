/* Display-only public score observations; never changes stored forecasts. */
(function(root){
'use strict';
const categories={football:'soccer',basketball:'basketball',hockey:'hockey',baseball:'baseball','american-football':'football'};
const alias={'nba:league':'nba','nhl:league':'nhl','of:en.1':'eng.1','of:en.2':'eng.2','of:es.1':'esp.1','of:it.1':'ita.1','of:fr.1':'fra.1','of:nl.1':'ned.1','of:pt.1':'por.1'};
const allowed=new Set(['all','eng.3','eng.4','eng.5','eng.fa','eng.league_cup','esp.2','ita.2','fra.2','ned.2','por.2','sco.2','aus.1','aus.w.1','ind.1','mex.1','arg.1','bra.1','gre.1','sui.1','aut.1','den.1','nor.1','swe.1','jpn.1','kor.1','uefa.europa.conf','eng.1','eng.2','esp.1','ita.1','fra.1','ned.1','bel.1','por.1','sco.1','usa.1','tur.1','ksa.1','uefa.champions','uefa.europa','nba','wnba','mens-college-basketball','womens-college-basketball','nhl','mlb','nfl','college-football']);
const normalize=x=>String(x||'').normalize('NFKD').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
const key=r=>r.key||r.league+':'+r.id;
const count=x=>typeof x==='number'&&Number.isInteger(x)&&x>=0?x:typeof x==='string'&&/^\d+$/.test(x)?Number(x):null;
const utcDay=t=>new Date(t).toISOString().slice(0,10).replaceAll('-','');
function matchEspn(row,evt,now){
 const c=evt?.competitions?.[0],parts=Array.isArray(c?.competitors)?c.competitors:[],h=parts.find(x=>x?.homeAway==='home'),a=parts.find(x=>x?.homeAway==='away');
 if(!h?.team||!a?.team||!c)return null;
 const start=Date.parse(c.date||evt.date),original=Date.parse(row.start);
 if(!Number.isFinite(start)||!Number.isFinite(original))return null;
 const direct=!alias[row.league]&&String(row.id)===String(evt.id)&&String(row.home_id)===String(h.team.id)&&String(row.away_id)===String(a.team.id)&&Math.abs(start-original)<=21600000&&(!row.forecast_at||Date.parse(row.forecast_at)<Math.min(start,original));
 const alt=alias[row.league]&&normalize(row.home)===normalize(h.team.displayName||h.team.name)&&normalize(row.away)===normalize(a.team.displayName||a.team.name)&&Math.abs(start-original)<=900000;
 if(!direct&&!alt)return null;
 const s=c.status||evt.status||{},t=s.type||{},detail=[t.name,t.description,t.detail,t.shortDetail].filter(Boolean).join(' ').toLowerCase();
 let state=null,home=null,away=null,display=String(t.shortDetail||t.detail||t.description||'').slice(0,100);
 if(/cancel|postpon|abandon|forfeit|suspend/.test(detail))state='inactive';
 else if(row.sport==='football'&&/penalt|aet|extra time|shootout|after extra/.test(detail))return null;
 else if(t.state==='post'&&t.completed===true&&start<now){state='final';home=count(h.score);away=count(a.score);if(home==null||away==null||(home===away&&!['football','american-football'].includes(row.sport)))return null;}
 else if(t.state==='in'&&start<=now){state='live';home=count(h.score);away=count(a.score);}
 else if(t.state==='pre')state='scheduled';
 if(!state)return null;
 return {state,home,away,detail:display,source:'ESPN public scoreboard',observed_at:new Date(now).toISOString()};
}
function matchLiga(row,evt,now){
 if(!evt||String(evt.matchID)!==String(row.id)||String(evt.team1?.teamId)!==String(row.home_id)||String(evt.team2?.teamId)!==String(row.away_id))return null;
 const raw=String(evt.matchDateTimeUTC||'');const start=Date.parse(raw+(/(?:Z|[+-]\d\d:\d\d)$/.test(raw)?'':'Z'));
 if(start!==Date.parse(row.start))return null;
 const final=evt.matchIsFinished===true,results=(Array.isArray(evt.matchResults)?evt.matchResults:[]).filter(x=>x?.resultTypeID===2);
 const score=results.length===1?results[0]:null,home=count(score?.pointsTeam1),away=count(score?.pointsTeam2);
 if(final&&start<now&&home!=null&&away!=null)return {state:'final',home,away,detail:'Final',source:'OpenLigaDB',observed_at:new Date(now).toISOString()};
 // OpenLigaDB's scheduled fixture alone cannot prove that play has started.
 return null;
}
function groups(rows,now){
 const g=new Map();
 for(const r of rows){
  const start=Date.parse(r.start),age=now-start;
  if(r.settled||r.inactive||!Number.isFinite(start)||age<-900000||age>86400000)continue;
  const code=r.league==='espn:all'?'all':alias[r.league]||r.league,cat=categories[r.sport];
  if(allowed.has(code)&&cat){
   // ESPN's date index can differ from Brussels day for overnight US games.
   for(const d of new Set([utcDay(start),utcDay(start-6*3600000)])){
    const url='https://site.api.espn.com/apis/site/v2/sports/'+cat+'/'+code+'/scoreboard?dates='+d+'&limit=500'+(code.includes('college')?'&groups=50':'');
    if(!g.has(url))g.set(url,{type:'espn',rows:[]});g.get(url).rows.push(r);
   }
  }else if(/^ol:bl[123]$/.test(code)){
   const d=new Date(start),year=d.getUTCFullYear()-(d.getUTCMonth()<6?1:0),url='https://api.openligadb.de/getmatchdata/'+code.slice(3)+'/'+year;
   if(!g.has(url))g.set(url,{type:'liga',rows:[]});g.get(url).rows.push(r);
  }
 }
 return g;
}
function actual(m,h,a){
 const k=m.id,l=m.line;
 if(k==='result')return h>a?'home':h<a?'away':'draw';
 if(k==='btts')return h>0&&a>0?'yes':'no';
 if(k.startsWith('dc_'))return (k==='dc_1X'&&h>=a||k==='dc_X2'&&a>=h||k==='dc_12'&&h!==a)?'yes':'no';
 if(k.startsWith('total_'))return h+a>l?'yes':'no';
 if(k.startsWith('handicap_')||k.startsWith('spread_'))return h+l>a?'yes':'no';
 if(k.startsWith('home_goals_')||k.startsWith('home_points_'))return h>l?'yes':'no';
 if(k.startsWith('away_goals_')||k.startsWith('away_points_'))return a>l?'yes':'no';
 if(k==='correct_score')return Math.max(h,a)<=5?h+'-'+a:'other';
 if(k==='result_btts')return actual({id:'result'},h,a)+'_'+actual({id:'btts'},h,a);
 return null;
}
function merge(old,next){
 if(!next)return old;
 if(old?.state==='final'&&next.state!=='final'||old?.state==='live'&&next.state==='scheduled')return old;
 return next;
}
function display(row,live){
 if(row.settled)return {state:'final',home:row.settled.home,away:row.settled.away,source:'Recorded result',observed_at:row.settled.settled_at,certified:true};
 if(row.status==='final'&&Number.isInteger(row.home_score)&&Number.isInteger(row.away_score))return {state:'final',home:row.home_score,away:row.away_score,source:row.source,certified:true};
 if(row.status==='inactive'||row.inactive)return {state:'inactive',detail:row.inactive?.reason||row.status_detail};
 return merge(row.live_status,live)||(row.status==='live'?{state:'live',home:row.home_score,away:row.away_score,source:row.source,observed_at:row.observed_at}:{state:'scheduled'});
}
const API={key,groups,matchEspn,matchLiga,merge,display,actual,count};
if(typeof module!=='undefined'&&module.exports)module.exports=API;else root.MatchLive=API;
})(typeof globalThis!=='undefined'?globalThis:this);
