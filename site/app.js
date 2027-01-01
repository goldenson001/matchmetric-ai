'use strict';
const $=id=>document.getElementById(id);
const main=$('main'), dialog=$('detail');
const SPORT={'football':'Football','basketball':'Basketball','hockey':'Ice hockey','baseball':'Baseball','american-football':'American football'};
const ICON={'football':'⚽','basketball':'🏀','hockey':'🏒','baseball':'⚾','american-football':'🏈'};
let D=null, sport='all', find='', league='all', availability='all', selectedMatch=null;
const liveScores=new Map();let liveBusy=false, snapshotBusy=false, snapshotFailed=false;
const liveNotices=new Map();let seenNotices=new Set();
try{const v=JSON.parse(localStorage.getItem('matchmetric-read-alerts')||'[]');if(Array.isArray(v))seenNotices=new Set(v.filter(x=>typeof x==='string').slice(-400))}catch{}
const externalHosts=new Set(['www.espn.com','espn.com','www.espn.co.uk','site.api.espn.com','api.openligadb.de','openligadb.de','www.openligadb.de','github.com','cdn.nba.com','api-web.nhle.com','opendatacommons.org','www.retrosheet.org','aleagues.com.au','almanacstats.com','govandals.com','osubeavers.com','westminstergriffins.com','www.fotmob.com','www.stevenagefc.com','www.tntsports.co.uk','www.ultimatealeague.com','www.flashscore.com','www.cu-fc.com','www.skysports.com','www.11v11.com','gozags.com','cbulancers.com','latechsports.com','the-odds-api.com','docs.github.com','core.telegram.org','t.me','fr.const-court.be','nl.const-court.be']);
function safeLink(v){if(typeof v!=='string')return false;if(v.startsWith('#')||/^data\/[a-z-]+\.json$/.test(v))return true;try{const u=new URL(v);return u.protocol==='https:'&&externalHosts.has(u.hostname)&&!u.username&&!u.password&&!u.port;}catch{return false;}}
function el(tag,props={},...children){
  const n=document.createElement(tag);
  for(const [k,v] of Object.entries(props)){if(v===null||v===undefined||(k==='href'&&!safeLink(v)))continue;if(k==='class')n.className=v;else if(k==='on')Object.entries(v).forEach(([ev,fn])=>n.addEventListener(ev,fn));else n.setAttribute(k,v);}
  for(const child of children.flat(Infinity))if(child!==null&&child!==undefined)n.append(child instanceof Node?child:document.createTextNode(String(child)));
  return n;
}
const fmt=n=>n==null?'—':(n*100).toFixed(1)+'%';
const int=n=>Number(n||0).toLocaleString('en-GB');
const date=v=>v?new Date(v.length===10?v+'T12:00:00+01:00':v).toLocaleDateString('en-GB',{timeZone:'Europe/Brussels',weekday:'short',day:'numeric',month:'short',year:'numeric'}):'Awaiting first run';
const clock=v=>v?new Date(v).toLocaleTimeString('en-GB',{timeZone:'Europe/Brussels',hour:'2-digit',minute:'2-digit'}):'—';
const updated=()=>D?.generated_at?clock(D.generated_at)+' Brussels':'Not generated';
function add(...nodes){main.append(...nodes)}
function heading(title,subtitle){return el('div',{class:'pagehead'},el('div',{},el('h1',{},title),el('p',{},subtitle)),el('div',{class:'dateblock'},el('strong',{},date(D.date)),el('small',{},'Edition '+clock(D.edition_generated_at||D.generated_at)+' · Results '+updated())))}
function metric(label,value,sub){return el('div',{class:'metric'},el('div',{class:'label'},label),el('div',{class:'value'},value),el('div',{class:'sub'},sub))}
function section(title,link,label){return el('div',{class:'sectionhead'},el('h2',{},title),link?el('a',{href:link},label):null)}
function empty(title,details,glyph='◉'){return el('div',{class:'empty'},el('div',{class:'glyph'},glyph),el('h3',{},title),el('p',{},details))}
function badge(t,status=''){return el('span',{class:'badge '+status},t)}
function warning(){
 if(snapshotFailed)return el('div',{class:'banner'},'Refresh failed. Showing the last loaded data; scores and forecast status may be stale.');
 const dparts=new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Brussels',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());const today=['year','month','day'].map(k=>dparts.find(p=>p.type===k).value).join('-');
 if(D.date&&D.date!==today)return el('div',{class:'banner'},'Daily edition is delayed. Showing '+D.date+' until today’s verified edition is available.');
 if(D.status==='initializing')return el('div',{class:'banner'},'First data collection is pending. No demonstration or fabricated predictions are shown.');
 if(D.status==='source_unavailable')return el('div',{class:'banner'},'Source retrieval failed. Current data is unavailable; retained records are not presented as newly collected fixtures.');
 const age=D.generated_at?(Date.now()-Date.parse(D.generated_at))/3600000:Infinity;
 if(age>8)return el('div',{class:'banner'},'Data is stale. Last snapshot is older than 8 hours; check the pipeline before relying on it.');
 if(D.status==='partial')return el('div',{class:'banner'},'Partial provider coverage. Unavailable leagues are listed in Data & models; no missing matches are fabricated.');
 return null;
}
function parlayCard(p){
 const cls=p.tier||'conservative', legs=p.legs||[];
 let range=p.kind==='btts_win'?'Two football matches · 35%+ per combination':p.kind==='builder'?(cls==='conservative'?'65%+ per same-match combination':cls==='balanced'?'50–64.9% per combination':'35–49.9% per combination'):(cls==='conservative'?'85%+ each leg':cls==='balanced'?'80–84.9% each leg':'70–79.9% each leg');
 if(p.kind==='corner_mega')range='5–8 distinct matches · research only · no verified bookmaker odds';
 if(p.threshold_basis==='joint')range=(legs.length?legs.length+' fixtures':'2–4 fixtures')+' · '+fmt(p.target_min)+(p.target_max>=1?'+':'–'+fmt(p.target_max))+' combined model estimate · '+fmt(p.min_leg_probability)+'+ per leg';
 if(p.minimum_quoted_decimal)range+=' · minimum '+p.minimum_quoted_decimal.toFixed(2)+' quoted decimal';
 else if(p.threshold_basis==='joint')range+=' · 2.00 odds target'+(p.quoted_combined_decimal!=null?' not reached':', unverified');
 const body=el('div',{class:'parlaybody'});
 if(!legs.length)body.append(el('div',{class:'parlayempty'},el('strong',{},'No qualifying parlay'),el('p',{},p.reason||'Awaiting eligible forecasts.')));
 else{
 for(const l of legs)body.append(el('div',{class:'leg'},el('div',{class:'legtop'},el('strong',{},l.home+' vs '+l.away),el('span',{class:'pnum'},fmt(l.p))),el('p',{},l.market+' · '+l.outcome),el('small',{},clock(l.start)+' · '+l.league+(l.quote?' · '+l.quote.decimal+' decimal (reported)':l.fair_decimal?' · Model fair '+l.fair_decimal+' · no quote':' · Quote unavailable'),l.qualification?el('small',{},int(l.qualification.n)+' relevant observations · '+fmt(l.qualification.observed)+' observed · '+(l.qualification.source||'holdout')):null,l.history_review?el('small',{},'Form verified · '+l.history_review.verified_meetings+' H2H · '+l.history_review.recent_h2h_hits+'/'+l.history_review.recent_h2h_n+' recent matching outcomes (descriptive)'):null)));
 body.append(el('div',{class:'joint'},el('div',{},el('small',{},'Combined estimate (independence assumption)'),el('div',{},el('strong',{},fmt(p.joint_estimate)))),badge(p.status||'pending',p.status==='lost'?'lost':p.status==='won'?'':'warn')));
 if(p.dependence_lower_bound!=null)body.append(el('small',{},'Dependence bounds (assuming calibrated legs): '+fmt(p.dependence_lower_bound)+'–'+fmt(p.dependence_upper_bound)));
 if(p.fair_decimal)body.append(el('small',{},'Model-implied fair decimal: '+p.fair_decimal+' (not a bookmaker offer)'));
 body.append(el('small',{},p.quoted_combined_decimal?'Quoted price product at publication: '+p.quoted_combined_decimal.toFixed(2)+' · '+(legs[0]?.quote?.provider||'source'):'Combined bookmaker price unavailable — 2.00 target not verified.'));
 }
 return el('div',{class:'card'},el('div',{class:'tierhead'},el('span',{class:'tiermark '+cls},cls==='conservative'?'◈':cls==='balanced'?'≋':'△'),el('div',{},el('h3',{},p.label),el('p',{},range))),body);
}
function defaultParlays(){return D.parlays?.length?D.parlays:[{tier:'conservative',label:'Conservative',legs:[]},{tier:'balanced',label:'Balanced',legs:[]},{tier:'higher',label:'Higher risk',legs:[]}]}
function best(m){
 const allowed=['result','btts','total_2.5','dc_1X','dc_X2','dc_12'];
 const selections=(m.markets||[]).filter(x=>allowed.includes(x.id)).flatMap(x=>x.outcomes.filter(y=>!x.id.startsWith('dc_')||y.id==='yes').map(y=>({market:x.label,market_id:x.id,line:x.line,...y})));
 return selections.sort((a,b)=>b.p-a.p)[0];
}
function liveFor(m){return MatchLive.display(m,liveScores.get(MatchLive.key(m)))}
function resultLabel(h,a){return h>a?'Home win · Away loss':h<a?'Away win · Home loss':'Draw'}
function scoreBoard(m){
 const v=liveFor(m),has=Number.isInteger(v.home)&&Number.isInteger(v.away);
 const pick=best(m),actual=has&&pick?MatchLive.actual({id:pick.market_id,line:pick.line},v.home,v.away):null;
 const stale=v.state==='live'&&v.observed_at&&Date.now()-Date.parse(v.observed_at)>180000;
 const state=v.state==='final'?'Final':v.state==='live'?(stale?'Last live score':'LIVE'):v.state==='inactive'?'Postponed / void':Date.now()>=Date.parse(m.start)?'Awaiting score':'Scheduled';
 return el('div',{class:'score-status'},el('div',{class:'score-top'},badge(state,v.state==='live'&&!stale?'live-badge':v.state==='inactive'?'warn':''),has?el('strong',{class:'match-score'},v.home+' : '+v.away):null),
 v.state==='final'&&has?el('div',{class:'score-result'},resultLabel(v.home,v.away),pick&&actual!=null?badge(pick.label+' · '+(pick.id===actual?'Won':'Lost'),pick.id===actual?'':'lost'):null):null,
 el('small',{class:'score-source'},v.detail&&v.state==='live'?v.detail+' · ':'',v.observed_at?'Updated '+clock(v.observed_at)+' · '+(v.source||'Score provider'):v.state==='inactive'?(v.detail||'Provider marked inactive'):null,v.state==='final'&&!v.certified?' · Awaiting archive settlement':'' ));
}
function historyBlocks(m,full=false){
 const c=m.display_history||m.context||{},hist=(name,rows)=>el('div',{class:'history-block'},el('strong',{},name),el('small',{class:'history-caption'},'Last five · '+(rows||[]).length+' available'),(rows||[]).length?[...rows].reverse().map(r=>el('div',{class:'history-line'},el('span',{},r.opponent||'Opponent',r.date?el('small',{},r.date):null),el('strong',{class:r.for>r.against?'form-win':r.for<r.against?'form-loss':'form-draw'},r.for+'–'+r.against),el('span',{class:'form-tag'},r.for>r.against?'W':r.for<r.against?'L':'D'))):el('small',{class:'note'},'No verified results available'));
 const h2h=full?(c.h2h_all||c.h2h||[]):(c.h2h||[]),total=(c.h2h_all||c.h2h||[]).length;
 return el('div',{class:'match-history'},hist(m.home,c.home_form),hist(m.away,c.away_form),el('div',{class:'history-block'},el('strong',{},'Head-to-head'),el('small',{class:'history-caption'},(full?'All verified meetings · ':'Latest meetings · ')+h2h.length+' of '+total+' verified'),h2h.length?[...h2h].reverse().map(h=>el('div',{class:'h2h-line'},el('small',{},h.date),el('span',{},h.home),el('strong',{},h.home_score+'–'+h.away_score),el('span',{},h.away))):el('small',{class:'note'},c.h2h_status==='first_meeting'?'Confirmed first meeting — no earlier H2H exists':'H2H not yet verified in connected sources')));
}
function historySources(m){
 const history=m.display_history||m.context||{};
 const links=new Map([...(history.h2h_all||history.h2h||[]),...(history.home_form||[]),...(history.away_form||[])].filter(r=>r.source_url).map(r=>[r.source_url,r.source||'Historical record']));
 if(history.h2h_status_source)links.set(history.h2h_status_source,'Official first-meeting confirmation');
 if(m.home==='Colchester United'&&m.away==='Rotherham United')links.set('https://www.cu-fc.com/news/2026/december/31/new-year-s-day-football-at-the-jobserve/','Colchester United official match preview');
 if(m.home==='Millwall'&&m.away==='Wolverhampton Wanderers')links.set('https://www.flashscore.com/match/football/millwall-6uz2cJBL/wolves-j3Azpf5d/h2h/overall/?mid=GWy1gqYj','Flashscore match H2H cross-check');
 return el('div',{class:'card'},el('h3',{},'Historical sources'),[...links].map(([href,label])=>el('p',{},el('a',{class:'source-link',href,target:'_blank',rel:'noopener noreferrer'},label))),links.size?null:el('small',{},'Historical source records are limited.'));}
function marketPreview(m){
 const base=m.markets||[];
 const shown=base.filter(x=>['result','btts','total_2.5'].includes(x.id));
 return shown.length?el('div',{class:'market-preview'},shown.map(x=>{const f=MatchFavorites.favorite([x]);return el('div',{},el('strong',{},x.label),el('span',{},f?f.outcome.label+' · '+fmt(f.outcome.p):'Unavailable'));})):null;
}
function matchRow(m){
 const b=best(m),v=liveFor(m),has=Number.isInteger(v.home)&&Number.isInteger(v.away);
 return el('button',{class:'match expanded-match',type:'button','data-match-key':MatchLive.key(m),on:{click:()=>showMatch(m)}},
 el('div',{class:'matchtime'},clock(m.start),el('small',{},m.league_name)),
 el('div',{class:'teams'},el('span',{class:'teamlabel'},m.home,has?el('strong',{class:'team-score'},v.home):null),el('span',{class:'teamlabel'},m.away,has?el('strong',{class:'team-score'},v.away):null)),
 el('div',{class:'matchpick'},el('strong',{},b?b.label:'Unavailable'),b?b.market:m.reason||'Insufficient evidence'),el('div',{class:'pnum'},b?fmt(b.p):'—'),scoreBoard(m),marketPreview(m),historyBlocks(m),el('span',{class:'small'},(m.markets||[]).length+(m.expanded_markets||[]).length+' market groups retained · Open favourites'));
}
function overview(){
 add(heading('Today’s intelligence','Daily match forecasts, evidence and risk-ranked selections.'),warning()||el('span',{}));
 add(el('div',{class:'hero'},el('div',{},el('div',{class:'eyebrow'},'MODEL '+D.version),el('h2',{},D.matches.length?'Forecasts grounded in results.':'Data-first forecasting.'),el('p',{},D.matches.length?'Match-level probabilities from historical form, scoring patterns and head-to-head evidence, tested against held-out results.':'The autonomous pipeline only publishes forecasts when actual historical and fixture data support them.')),el('div',{class:'hero-graphic','aria-hidden':'true'},[30,50,42,66,79,100].map(v=>el('i',{style:'--height:'+v+'%'})))));
 add(el('div',{class:'metrics'},metric('Predicted matches',int(D.matches.length),int(D.matches.length+D.unavailable.length)+' total discovered fixtures · Brussels'),metric('Historical results',int(D.historical_results),'Rolling archive · '+int((D.historical_corpus?.matches||0)+(D.multisport_corpus?.matches||0))+' separate research results'),metric('Match-result accuracy',fmt(D.performance.result_accuracy),int(D.performance.result_count)+' evaluated results'),metric('Provider coverage',D.coverage.filter(x=>x.today_ok).length+' / '+(D.coverage.length||25),'Configured source feeds reporting')));
 add(section('Daily parlay candidates','#parlays','View all parlays'),el('div',{class:'panels'},defaultParlays().map(parlayCard)),el('p',{class:'footnote'},'Each leg is a model estimate. The combined chance assumes independence; parlays may lose even when individual probabilities are high.'));
 add(section('BTTS combinations','#combinations','View BTTS + win, DC and over 2.5'),el('div',{class:'card inline'},el('div',{},el('strong',{},'Football combination explorer'),el('p',{class:'small'},'Every modeled home, away and double-chance candidate; no minimum probability for display.')),el('a',{href:'#combinations'},'Explore')));
 add(section('Bet builders','#builders','Explore combinations'),el('div',{class:'card inline'},el('div',{},el('strong',{},int((D.matches||[]).filter(m=>m.builder).length)+' matches with same-game forecasts'),el('p',{class:'small'},'Joint probabilities and fair odds, not sportsbook quotes.')),el('a',{href:'#archive'},'All-time archive')));
 add(section('Match explorer','#matches','All matches'));
 if(D.matches.length||D.unavailable.length)add(el('div',{class:'matchlist'},[...D.matches,...D.unavailable].map(matchRow)));
 else add(empty('No live predictions yet','The first automated run collects real results, trains the models and publishes the upcoming fixtures.','◉'));
}
function filters(){
 const sports=el('div',{class:'sportrow'},[['all','All sports'],...Object.entries(SPORT)].map(([key,label])=>el('button',{type:'button',class:'chip '+(sport===key?'active':''),on:{click:()=>{sport=key;league='all';render()}}},key==='all'?label:ICON[key]+' '+label+' · '+[...D.matches,...D.unavailable].filter(m=>m.sport===key).length)));
 const leagueChoices=[...new Map([...D.matches,...D.unavailable].filter(m=>sport==='all'||sport===m.sport).map(m=>[m.league,m.league_name])).entries()].sort((a,b)=>a[1].localeCompare(b[1]));
 const input=el('input',{type:'search',placeholder:'Search teams or leagues',value:find,'aria-label':'Search matches',on:{input:e=>{find=e.target.value;renderResults()}}});
 const select=el('select',{'aria-label':'League',on:{change:e=>{league=e.target.value;renderResults()}}},el('option',{value:'all'},'All leagues'),leagueChoices.map(([k,v])=>el('option',{value:k},v)));
 select.value=league;
 const avail=el('select',{'aria-label':'Forecast availability',on:{change:e=>{availability=e.target.value;renderResults()}}},el('option',{value:'all'},'All fixtures'),el('option',{value:'yes'},'Predicted'),el('option',{value:'no'},'No pre-match forecast'));avail.value=availability;
 return [sports,el('div',{class:'searchbar'},input,select,avail)];
}
function matches(){
 add(heading('Match explorer','All discovered daily fixtures · live scores · verified pre-forecast history. Newly discovered fixtures appear separately; issued forecasts remain frozen.'),warning()||el('span',{}),...filters(),el('div',{id:'results'}));renderResults();
}
function renderResults(){
 const target=$('results');if(!target)return;target.replaceChildren();
 const q=find.toLowerCase().trim();
 const items=[...D.matches,...D.unavailable].filter(m=>(sport==='all'||m.sport===sport)&&(league==='all'||m.league===league)&&(availability==='all'||(availability==='yes')===!!m.markets)&&(!q||(m.home+' '+m.away+' '+m.league_name).toLowerCase().includes(q))).sort((a,b)=>a.start.localeCompare(b.start));
 target.append(el('p',{class:'footnote'},int(items.length)+' matching fixtures · '+int(items.filter(m=>m.markets).length)+' predicted · Click for details'));
 if(!items.length)target.append(empty('No matching fixtures','Change the filters or check source availability. New fixtures are added by the daily pipeline.'));
 else target.append(el('div',{class:'matchlist'},items.map(matchRow)));
}
function parlays(){
 add(heading('Daily parlays','Targets 2.00+ decimal odds using 2–4 distinct fixtures when verified prices support it. Unpriced forecasts remain visible.'),warning()||el('span',{}),el('div',{class:'panels'},defaultParlays().map(parlayCard)),el('p',{class:'footnote'},'New risk tiers apply to the entire multi-leg model estimate, with a separate minimum per leg and held-out evidence. Archived tickets retain their original per-leg tiers. A combined estimate is not an empirically established win rate. Prices are displayed only if returned explicitly by the provider. Up to three distinct tickets per risk tier, with no fixture reused within the standard series. A 2.00 decimal requires more than a 50% win rate for profit at equal stakes, before any costs. More tickets do not ensure profit; series can overlap. Previously issued tickets remain visible and archived; unquoted forecasts do not prove the odds target.'));
 add(el('p',{class:'footnote'},el('a',{href:'data/coverage-policy-replay.json',target:'_blank',rel:'noopener noreferrer'},'Compare original, rejected and revised thresholds on historical results.'),el('span',{},' · '),el('a',{href:'data/championship-cold-replay.json',target:'_blank',rel:'noopener noreferrer'},'Championship limited-history validation')));
 add(section('Corner combo mega parlay','#corners','View corner combinations'),el('div',{class:'panels'},(D.corner_parlays||[]).map(parlayCard)));
 add(section('Recent parlay history','#archive','Full archive'));
 if(D.history_parlays.length)add(el('div',{class:'coverage-list'},D.history_parlays.map(p=>el('div',{class:'card inline'},el('div',{},el('strong',{},p.label+' · '+date(p.date)),el('p',{class:'small'},p.legs.length+' legs · '+fmt(p.joint_estimate)+' combined estimate')),badge(p.status,p.status==='lost'?'lost':p.status==='won'?'':'warn')))));
 else add(empty('No archived parlays','Qualifying selections are frozen once published; a known losing leg settles a lost ticket.','∷'));
}
function bar(p,actual=false){return el('div',{class:'bartrack'},el('div',{class:'barfill '+(actual?'actual':''),style:'width:'+Math.max(0,Math.min(100,(p||0)*100))+'%'}))}
function performance(){
 const p=D.performance;
 add(heading('Performance','Verify real out-of-sample results. Every frozen forecast remains accountable.'),el('div',{class:'metrics'},metric('Settled matches',int(p.events_settled),'Final results, not wins'),metric('Match-result accuracy',fmt(p.result_accuracy),int(p.result_count)+' evaluated results'),metric('Match-result Brier',p.result_brier==null?'—':p.result_brier.toFixed(3),'Lower is better'),metric('Parlays won',int(p.parlays_won)+' / '+int(p.parlays_settled),'Actual settled tickets')));
 const health=D.monitoring||{}, shadow=D.challenger_prospective||{}, histShadow=D.challenger_research||{}, corners=D.corner_policy_replay||{};
 if(health.schema)add(section('Operational health'),el('div',{class:'metrics'},metric('Edition delay',health.publication_delay_minutes==null?'Unknown':int(health.publication_delay_minutes)+' min','Relative to 00:30 Brussels'),metric('Overdue final scores',int(Object.values(health.overdue_scores||{}).reduce((a,b)=>a+b,0)),'More than six hours since kickoff'),metric('Unresolved stat outcomes',int(Object.values(health.unsettled_stats||{}).reduce((a,b)=>a+b,0)),'Missing stats are not losses')),el('p',{class:'note'},'A delayed provider score or missing statistic is reported, not guessed.'));
 if(health.schema)add(section('In-play observation research'),el('div',{class:'card'},el('p',{class:'note'},'Actual live scoreboard snapshots are collected during scheduled runs. A separate half-time shadow model is evaluated against final scores; no in-play betting alerts are enabled without independent validation and live prices.'),el('p',{},int(Object.values(health.live_research||{}).reduce((a,v)=>a+v.samples,0))+' observed live snapshots · '+int(Object.values(health.live_research||{}).reduce((a,v)=>a+v.settled_matches,0))+' completed matches with observations'),el('p',{},int(health.halftime_shadow?.recorded||0)+' recorded half-time research forecasts · '+int(health.halftime_shadow?.settled||0)+' evaluated'),el('p',{class:'note'},int(health.stat_pending_matches)+' completed fixtures have unresolved stat outcomes; '+int(health.stat_overdue_matches)+' kicked off more than six hours ago.')));
 if(histShadow.leagues)add(section('Basketball challenger · held-forward research'),el('p',{class:'note'},histShadow.scope),el('div',{class:'card coverage-list'},Object.entries(histShadow.leagues).map(([k,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},k),el('span',{class:'label'},int(v.n)+' paired games · '+int(v.days)+' test days')),el('div',{},el('strong',{},fmt(v.incumbent_accuracy)+' → '+fmt(v.challenger_accuracy)),el('span',{class:'label'},v.n?'Brier '+v.incumbent_brier.toFixed(3)+' → '+v.challenger_brier.toFixed(3):'No paired test'))))),el('a',{class:'source-link',href:'data/challenger-research.json',target:'_blank',rel:'noopener noreferrer'},'Research report and input hashes'));
 add(section('Basketball challenger · prospective'),Object.keys(shadow).length?el('div',{class:'card coverage-list'},Object.entries(shadow).map(([k,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},k),el('span',{class:'label'},int(v.issued)+' recorded before kickoff · '+int(v.n)+' evaluated')),el('div',{},el('strong',{},v.n?fmt(v.incumbent_accuracy)+' → '+fmt(v.challenger_accuracy):'Awaiting settlements'),el('span',{class:'label'},'Research only; no automatic promotion'))))):empty('Awaiting new challenger forecasts','Existing forecasts are not backfilled. New basketball matches with sufficient history will be recorded prospectively.'));
 if(corners.policy)add(section('Corner mega policy replay'),el('div',{class:'card'},el('p',{class:'note'},corners.scope),el('p',{},int(corners.source_corner_matches)+' actual corner-stat matches · '+int(corners.tickets)+' reconstructed tickets · '+int(corners.wins)+' won'),el('p',{class:'note'},'Small or missing samples cannot establish reliability.'),el('a',{class:'source-link',href:'data/corner-policy-replay.json',target:'_blank',rel:'noopener noreferrer'},'Full policy replay')));
 const additional=Object.entries(health.market_metrics||{}).filter(([k])=>k.includes(':stat_')||k.includes(':ext_')||k.includes(':player_'));
 if(additional.length)add(section('Published extended-market performance'),el('p',{class:'note'},'Accuracy is for the most probable outcome (including No), not the success rate of the named positive combination. Small samples are not proof of reliability.'),el('div',{class:'card coverage-list'},additional.map(([k,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},k.replaceAll('_',' ')),el('span',{class:'label'},int(v.n)+' settled · predicted '+fmt(v.mean_confidence))),el('strong',{},fmt(v.accuracy)+' · Brier '+v.brier.toFixed(3))))));
 const sameTime=Object.entries(health.same_time_prices||{});
 if(health.schema)add(section('Strict same-time price benchmark'),sameTime.length?el('div',{class:'card coverage-list'},sameTime.map(([k,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},k),el('span',{class:'label'},int(v.n)+' matched pre-issue quotes')),el('strong',{},v.model_brier.toFixed(3)+' vs '+v.market_brier.toFixed(3))))):empty('No eligible same-time quotes','Quotes retrieved after forecast issuance are excluded from this benchmark.'));
 const qbasket=p.quoted_market_performance?.['basketball:result'];if(qbasket?.n>=20&&qbasket.model_brier>qbasket.market_brier)add(el('div',{class:'banner'},'Basketball winner model has worse Brier loss than retained bookmaker prices on '+qbasket.n+' matched results. Prices may be captured later than forecasts; this is not a same-time comparison. No proven betting advantage.'));
 if(p.daily_accuracy)add(section('Daily published wins and losses'),el('div',{class:'card coverage-list'},Object.entries(p.daily_accuracy).slice(0,30).map(([d,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},d),el('span',{class:'label'},int(v.settled)+' final scores')),el('div',{},el('strong',{},v.display_won+' / '+v.display_count+' displayed picks won'),el('span',{class:'label'},v.result_won+' / '+v.result_count+' outright results correct'))))));
 const cal=el('div',{class:'card'},el('h2',{},'Calibration'),el('p',{class:'note'},'Green = average model confidence; blue = observed success. Small bins are noisy; multiple markets from a match are correlated.'));
 if(p.buckets.length)cal.append(el('div',{class:'calibration'},p.buckets.map(b=>el('div',{class:'calrow'},el('small',{},b.range),bar(b.predicted),el('small',{},fmt(b.predicted)),bar(b.observed,true),el('small',{},fmt(b.observed))))));
 else cal.append(empty('Calibration pending','Forecasts must be settled before actual performance can be measured.','▤'));
 const sportcard=el('div',{class:'card'},el('h2',{},'Published market accuracy by sport'),el('div',{class:'coverage-list'},Object.entries(p.sports||{}).map(([k,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},SPORT[k]||k),el('span',{class:'label'},int(v.n)+' markets')),el('strong',{},fmt(v.accuracy))))));
 if(!Object.keys(p.sports||{}).length)sportcard.append(el('p',{class:'note'},'No settled forecasts yet.'));
 add(el('div',{class:'twocol'},cal,sportcard),section('Market-specific published performance'),el('div',{class:'card coverage-list'},Object.entries(p.market_breakdown||{}).map(([k,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},k),el('span',{class:'label'},int(v.n)+' settled market groups')),el('strong',{},fmt(v.accuracy)+' · Brier '+v.brier.toFixed(3))))),section('Chronological model validation'),el('p',{class:'footnote'},'Separate chronological fit, promotion and untouched qualification samples with a six-hour embargo. Historical tests are separate from published wins.'));
 const quoted=Object.entries(p.quoted_market_performance||{});
 add(section('Live quoted-market evidence'),quoted.length?el('div',{class:'card coverage-list'},quoted.map(([k,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},k),el('span',{class:'label'},int(v.n)+' settled · earliest retained pre-match quote')),el('div',{},el('strong',{},fmt(v.model_accuracy)+' vs '+fmt(v.market_accuracy)),el('span',{class:'label'},'Model vs market Brier '+v.model_brier.toFixed(3)+' vs '+v.market_brier.toFixed(3)))))):empty('Awaiting settled price observations','Moneyline, BTTS and selected totals are recorded when actually supplied. No synthetic combined odds.'),el('p',{class:'note'},'A quote can be later than the frozen forecast; this is not a same-time comparison.'));
 const hist=D.historical_corpus||{},research=D.research||{};
 if(hist.matches)add(section('Open historical research archive'),el('div',{class:'card'},el('h2',{},int(hist.matches)+' verified-format historical results'),el('p',{class:'note'},hist.first_date+' – '+hist.last_date+' · '+hist.shards+' completed-season files · OpenFootball CC0. Separate from the rolling live results to avoid duplicate training and false settlements.'),el('a',{class:'source-link',href:'https://github.com/openfootball/football.json',target:'_blank',rel:'noopener noreferrer'},'Historical data source')));
 if(research.daily_portfolio)add(section('Historical ticket-day results'),el('div',{class:'card coverage-list'},Object.entries(research.daily_portfolio).map(([k,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},k),el('span',{class:'label'},int(v.tickets_settled)+' reconstructed tickets · no ROI')),el('strong',{},v.days_any_win+' / '+v.days_complete+' days with a win')))));
 if(research.aggregate?.n)add(section('Independent chronological research'),el('div',{class:'metrics'},metric('Retrospective results',int(research.aggregate.n),'Later season; earlier data only'),metric('Candidate accuracy',fmt(research.aggregate.hit),'Results-only replay'),metric('Frequency baseline',fmt(research.aggregate.baseline_hit),'Same tested matches'),metric('Candidate Brier',research.aggregate.brier.toFixed(3),'Lower is better')),el('p',{class:'note'},research.scope||'Research results are not live accuracy.'),el('div',{class:'card coverage-list'},(research.competitions||[]).map(x=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},x.canonical_league),el('span',{class:'label'},x.candidate+' · '+x.test_season+' · '+int(x.result.n)+' matches')),el('div',{},el('strong',{},fmt(x.result.hit)),el('span',{class:'label'},x.research_gate_passed?'Research gate passed':'Baseline retained in research'))))),el('div',{class:'card coverage-list'},Object.entries(research.tickets||{}).map(([k,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},k.replace(':',' · ')),el('span',{class:'label'},int(v.n)+' reconstructed tickets · no historical odds')),el('strong',{},fmt(v.observed))))),el('a',{class:'source-link',href:'data/research.json',target:'_blank',rel:'noopener noreferrer'},'Full research metrics'));
 const open=D.open_research||{}, odds=open.closing_odds, timing=open.goal_timing;
 if(odds||timing)add(section('Licensed historical data sources'),el('div',{class:'card coverage-list'},Object.entries(open).map(([k,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},k==='closing_odds'?'Odds-API.io closing-price sample':'Football Charts goal-timing sample'),el('span',{class:'label'},v.license+' · '+(v.status==='verified'?'Downloaded and evaluated':'Download or validation failed; retry scheduled')),el('a',{class:'source-link',href:v.source,target:'_blank',rel:'noopener noreferrer'},'Original dataset')),badge(v.status==='verified'?'Verified import':'Unavailable',v.status==='verified'?'':'warn')))));
 if(odds?.status==='verified')add(section('Closing-moneyline benchmark'),el('p',{class:'note'},odds.scope),el('div',{class:'card coverage-list'},Object.entries(odds.leagues).map(([k,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},k),el('span',{class:'label'},int(v.n)+' identical evaluated matches · '+int(v.priced_events)+' priced')),el('div',{},el('strong',{},v.n?fmt(v.model_accuracy)+' vs '+fmt(v.market_accuracy):'Insufficient history'),el('span',{class:'label'},v.n?'Model vs no-vig market Brier '+v.model_brier.toFixed(3)+' vs '+v.market_brier.toFixed(3):''))))));
 if(timing?.status==='verified')add(section('Half-time and combination research'),el('div',{class:'metrics'},metric('Valid historical matches',int(timing.valid),int(timing.leagues)+' leagues'),metric('Half-time goal Brier',timing.halftime_goal_brier.toFixed(3),int(timing.n)+' chronological tests'),metric('League baseline Brier',timing.baseline_brier.toFixed(3),'Lower is better')),el('p',{class:'note'},timing.scope),el('div',{class:'card coverage-list'},Object.entries(timing.combination_frequencies).map(([k,v])=>el('div',{class:'coverage-row'},el('span',{},k.replaceAll('_',' ')),el('strong',{},fmt(v))))));
 if(odds||timing)add(el('a',{class:'source-link',href:'data/open-research.json',target:'_blank',rel:'noopener noreferrer'},'Full source revisions, checksums and benchmark results'));
 const sample=D.btts_price_research;
 if(sample?.source)add(section('Historical BTTS and over 2.5 odds'),el('p',{class:'note'},sample.scope||'Research sample unavailable; retry scheduled.'),el('div',{class:'card coverage-list'},Object.entries(sample.markets||{}).map(([k,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},k),el('span',{class:'label'},int(v.n)+' matched evaluations · '+v.bookmaker)),el('div',{},el('strong',{},fmt(v.model_accuracy)+' vs '+fmt(v.market_accuracy)),el('span',{class:'label'},'Model vs market Brier '+v.model_brier.toFixed(3)+' vs '+v.market_brier.toFixed(3)))))),el('a',{class:'source-link',href:'data/btts-price-research.json',target:'_blank',rel:'noopener noreferrer'},'Aggregate benchmark results'),el('a',{class:'source-link',href:'https://www.football-charts.com/data',target:'_blank',rel:'noopener noreferrer'},sample.attribution+' · research sample (no raw redistribution)'));
 const eu=D.euro_odds_research;
 if(eu?.status==='verified')add(section('European historical model comparison'),el('p',{class:'note'},eu.scope),el('div',{class:'metrics'},metric('Evaluated matches',int(eu.n),'Matched historical moneylines'),metric('Balanced accuracy',fmt(eu.balanced_accuracy),'Fixed score model'),metric('Earlier-selected candidate',fmt(eu.candidate_accuracy),'Separate test season'),metric('Closing market benchmark',fmt(eu.market_accuracy),'Later information; not model input')),el('div',{class:'card coverage-list'},Object.entries(eu.leagues||{}).map(([k,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},k),el('span',{class:'label'},int(v.n)+' matches · '+v.candidate)),el('strong',{},v.balanced_brier.toFixed(3)+' → '+v.candidate_brier.toFixed(3))))),el('a',{class:'source-link',href:'data/euro-odds-research.json',target:'_blank',rel:'noopener noreferrer'},'Aggregate Brier scores and joint-market calibration · Min Maxxxer, ODbL 1.0'));
 const policy=eu?.ticket_replay;
 if(policy?.policies)add(section('European daily-ticket policy replay'),el('p',{class:'note'},policy.scope),el('p',{class:'note'},int(policy.forecastable_matches)+' forecastable matches · '+int(policy.days)+' historical match days. Historical results, not live performance.'),el('div',{class:'card coverage-list'},Object.entries(policy.policies).flatMap(([name,report])=>Object.entries(report.tiers||{}).map(([k,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},name+' · '+k.replace(':',' / ')),el('span',{class:'label'},int(v.n)+' reconstructed tickets · '+int(v.wins)+' won')),el('div',{},el('strong',{},fmt(v.observed)),el('span',{class:'label'},'Mean model estimate '+fmt(v.mean_estimate))))))));
 const replay=D.college_coverage_replay;
 if(replay?.leagues)add(section('College coverage paired replay'),el('p',{class:'note'},replay.scope),el('div',{class:'card coverage-list'},Object.entries(replay.leagues).map(([k,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},k),el('span',{class:'label'},v.old_coverage+' → '+v.new_coverage+' forecastable of '+v.sample+' games')),el('strong',{},v.paired_n?v.before_brier.toFixed(3)+' → '+v.after_brier.toFixed(3)+' Brier':'No paired test')))));
 const college=D.college_history;
 if(college?.source)add(section('College basketball historical coverage'),el('p',{class:'note'},college.scope),el('div',{class:'card coverage-list'},Object.entries(college.leagues||{}).map(([k,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},k),el('span',{class:'label'},int(v.completed_matches)+' finalized historical games · '+(v.observed_at||'source unavailable'))),badge(v.status==='unavailable'?'Unavailable':v.status==='stale'?'Cached; source temporarily unavailable':'Imported',v.status==='unavailable'?'warn':'')))),el('p',{class:'note'},int(D.data_integrity?.college_history?.added)+' additional exact-ID games available this run; '+int(D.data_integrity?.college_history?.conflicting_event_ids)+' conflicting IDs excluded.'),el('a',{class:'source-link',href:'https://github.com/sportsdataverse/sportsdataverse-data',target:'_blank',rel:'noopener noreferrer'},'Data: SportsDataverse (sportsdataverse.org), CC BY 4.0 compilation'));
 const injuries=D.nfl_injury_research;
 if(injuries?.source)add(section('NFL injury-report coverage'),el('p',{class:'note'},injuries.scope||'Data unavailable; retry scheduled.'),el('div',{class:'card coverage-list'},Object.entries(injuries.seasons||{}).map(([k,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},'NFL '+k),el('span',{class:'label'},int(v.source_rows)+' source rows · '+int(v.timestamped_pre_kickoff_rows)+' pre-kickoff timestamped reports')),badge(v.status==='verified'?'Imported':'Unavailable',v.status==='verified'?'':'warn')))),el('a',{class:'source-link',href:'data/nfl-injury-research.json',target:'_blank',rel:'noopener noreferrer'},'Observed team counts and source provenance'),el('a',{class:'source-link',href:'https://github.com/nflverse/nflverse-data',target:'_blank',rel:'noopener noreferrer'},'nflverse · CC BY 4.0'));
 const extra=D.multisport_corpus||{}, xr=D.multisport_research||{};
 if(extra.sources)add(section('Additional historical sports'),el('div',{class:'card coverage-list'},Object.entries(extra.sources).map(([k,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},k.toUpperCase()+' · '+v.source),el('span',{class:'label'},int(v.matches)+' valid scores · '+(v.first_date||'pending')+' – '+(v.last_date||'pending')+' · '+v.license)),badge(v.matches?'Imported':'Awaiting data',v.matches?'':'warn')))),el('p',{class:'note'},extra.retrosheet_notice||''));
 if(xr.leagues)add(section('Multi-sport chronological test'),el('p',{class:'note'},xr.scope),el('div',{class:'card coverage-list'},Object.entries(xr.leagues).map(([k,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},k.toUpperCase()+' · '+v.test_season),el('span',{class:'label'},int(v.result.n)+' results · '+int(v.market_count)+' market evaluations · '+v.candidate)),el('div',{},el('strong',{},fmt(v.result.hit)+' vs '+fmt(v.result.base_hit)),el('span',{class:'label'},'Brier '+v.result.brier.toFixed(3)+' vs '+v.result.base_brier.toFixed(3)))))),el('a',{class:'source-link',href:'data/multisport-research.json',target:'_blank',rel:'noopener noreferrer'},'Full multi-sport results and market metrics'));
 add(section('Frozen rolling-archive replay'),el('div',{class:'card'},el('p',{class:'note'},'A separate offline replay covers football, basketball and hockey using historical scores only. Match predictions and calibrated market outcomes are not guarantees; bet-builder hit rates remain substantially lower than individual market confidence.'),el('a',{class:'source-link',href:'data/rolling-replay.json',target:'_blank',rel:'noopener noreferrer'},'Inspect frozen replay: market, result and ticket metrics')));
 const fb=Object.entries(D.feedback_calibration||{});if(fb.length)add(el('div',{class:'card coverage-list'},el('h3',{},'Feedback from locked forecasts · diagnostic only'),fb.map(([sport,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},SPORT[sport]||sport),el('span',{class:'label'},v.samples+' settled matches · '+v.holdout+' holdout')),badge(v.improved?'Feedback candidate · research only':'Baseline retained','warn')))));
 const portfolio=Object.entries(p.daily_portfolio||{});
 if(portfolio.length)add(section('Daily ticket-series performance'),el('div',{class:'card coverage-list'},portfolio.map(([k,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},k),el('span',{class:'label'},v.days_pending+' days pending · '+v.tickets_settled+' known results')),el('strong',{},v.days_any_win+' / '+v.days_complete+' complete days with a win')))));
 const ticketRows=Object.entries(p.ticket_breakdown||{});
 add(section('All-time tickets by category'),ticketRows.length?el('div',{class:'card coverage-list'},ticketRows.map(([k,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},k.replace(':',' · ')),el('span',{class:'label'},v.pending+' pending · '+v.void+' void')),el('strong',{},v.won+' won / '+v.lost+' lost')))):empty('No settled ticket series','Qualifying tickets will be tracked separately by type and tier.'));
 const comboRows=Object.entries(p.builder_breakdown||{});
 add(section('All-time builder combination accuracy'),comboRows.length?el('div',{class:'card coverage-list'},comboRows.map(([k,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},k.replaceAll('+',' + ')),el('span',{class:'label'},int(v.n)+' settled · predicted '+fmt(v.mean_probability))),el('strong',{},'Observed '+fmt(v.observed)+' · Brier '+v.brier.toFixed(3))))):empty('Builder results pending','Combination-level results appear after real games finish.'));
 const items=Object.entries(D.validation);
 if(items.length)add(el('div',{class:'card coverage-list'},items.map(([id,v])=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},D.coverage.find(x=>x.name&&(D.matches.find(m=>m.league===id)?.league_name===x.name))?.name||D.matches.find(m=>m.league===id)?.league_name||id),el('span',{class:'label'},v.model+' · '+int(v.holdout_events)+' holdout matches')),el('div',{},el('strong',{},v.brier==null?'Awaiting sample':v.brier.toFixed(3)),el('span',{class:'label'},'Brier'))))));
 else add(empty('No validation samples yet','The model requires historical results before validation.'));
}
function sources(){
 add(heading('Data & models','Source coverage, evidence provenance and the autonomous learning process.'),warning()||el('span',{}));
 add(el('div',{class:'twocol'},el('div',{class:'card'},el('h2',{},'Prediction engine'),el('p',{class:'note'},'Football: goal-distribution model with recent performance, opponent scoring/defending, venue and available H2H. Other sports: league-aware margin and total distributions.'),el('p',{class:'note'},'Daily walk-forward validation selects among five model settings using earlier data only, with a six-hour purge and a separate chronological holdout. Model selection and bounded calibration use independent chronological evidence. Locked-forecast feedback is diagnostic only; candidates are not automatically promoted from those results. Improvement is measured, not guaranteed.'),el('p',{class:'note'},'The optional language-model summary never invents or changes probability estimates. '+(D.ai?.note||''))),el('div',{class:'card'},el('h2',{},'Source policy'),el('p',{class:'note'},'Expanded ESPN public scoreboards, OpenLigaDB, openfootball and NBA/NHL schedule fallback feeds; team records derived from completed matches, provider-reported odds when returned, and relevant ESPN news headlines. The ESPN interface is unofficial and has no assured availability. OpenLigaDB data is attributed in the footer and available under ODbL 1.0.'),el('p',{class:'note'},'Historical display supplements: OpenFootball England and European archives, ESPN team-season schedules and NHL club-season schedules. Flashscore is a manual cross-check, not an automated feed. Supplemental results do not alter issued probabilities.'),el('p',{class:'note'},'Injuries or suspension-related headlines trigger a candidate exclusion. Unverified news is not converted into fake numerical adjustments.'),el('p',{class:'note'},'Expanded markets use separate historical match-summary statistics for corners, shots, cards, fouls, offsides, half-time and player starts when available. They are experimental and never inferred from full-time goals. Only the dedicated research corner-combo ticket uses screened corner data. Projected lines are model lines, not sportsbook quotes.'),el('a',{class:'source-link',href:'https://github.com/goldenson001/matchmetric-ai/actions',target:'_blank',rel:'noopener noreferrer'},'Inspect scheduled pipeline runs'))));
 const explorer=[...(D.matches||[]),...(D.unavailable||[])],formComplete=explorer.filter(m=>{const h=m.display_history||m.context||{};return (h.home_form||[]).length>=5&&(h.away_form||[]).length>=5}).length,h2hComplete=explorer.filter(m=>(m.display_history||m.context||{}).h2h?.length>0).length;
 add(section('Historical display coverage'),el('div',{class:'card'},el('p',{class:'note'},int(formComplete)+' / '+int(explorer.length)+' fixtures have five recent scores for both teams · '+int(h2hComplete)+' fixtures have at least one verified H2H · '+int(explorer.filter(m=>m.display_history?.h2h_status==='first_meeting').length)+' confirmed first meetings.'),el('p',{class:'note'},int(D.team_history?.rows)+' distinct supplemental team-schedule results cached · '+int(D.team_history?.successful)+' successful requests and '+int(D.team_history?.failed)+' failed requests this run. Empty H2H is not proof teams never played.'),el('p',{class:'note'},int(D.deep_history?.shards)+' England season archives cached. The pipeline prioritizes gaps automatically.')));
 add(el('div',{class:'card'},el('h3',{},'History-aware ticket policy replay'),el('p',{class:'note'},'Championship chronological holdout: previous policy 120/216 wins (55.6%); history-completeness review 108/196 wins (55.1%). Stronger data coverage, no demonstrated accuracy gain. Historical H2H is not a probability boost.'),el('a',{class:'source-link',href:'data/history-review-replay.json',target:'_blank',rel:'noopener noreferrer'},'Inspect historical replay and archive hashes')));
 const ex=D.expanded_status||{};add(el('div',{class:'card'},el('h3',{},'Expanded market coverage'),el('p',{class:'note'},int(ex.fixtures_with_score_markets)+' fixtures with additional goal outcomes · '+int(ex.fixtures_with_stat_markets)+' with detailed-stat forecasts · '+int(ex.fixtures_with_player_markets)+' with starter-dependent player markets. '+int(ex.stat_records)+' cached completed-match stat records.'),el('p',{class:'note'},'Chronological research replay: '+Object.keys(ex.replay||{}).length+' market groups evaluated. Only the experimental corner ticket uses independently screened corner combinations. Locked supplemental outcomes settled: '+int(Object.values(ex.observed||{}).reduce((n,v)=>n+v.n,0))+'.'),el('a',{class:'source-link',href:'data/expanded-score-replay.json',target:'_blank',rel:'noopener noreferrer'},'Score-derived market holdout results'),Object.keys(ex.replay||{}).length?el('details',{},el('summary',{},'View historical market evaluation'),Object.entries(ex.replay).map(([k,v])=>el('div',{class:'coverage-row'},el('span',{},k),el('span',{},int(v.n)+' samples · '+fmt(v.accuracy)+' accuracy · Brier '+v.brier.toFixed(3))))):null));
 add(section('League coverage'),el('p',{class:'footnote'},int(D.historical_results)+' unique results · '+int(D.data_integrity?.duplicate_results)+' duplicates removed · '+int(D.data_integrity?.conflicting_results)+' conflicting groups excluded.'));
 if(D.coverage.length)add(el('div',{class:'card coverage-list'},D.coverage.map(c=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},ICON[c.sport]+' '+c.name),el('span',{class:'label'},int(c.events)+' parsed in this run'+(c.last_error?' · '+c.last_error:''))),badge(c.today_ok?'Reporting':'Unavailable',c.today_ok?'':'warn')))));
 else add(empty('Source coverage pending','The first successful pipeline run will display actual provider responses.'));
 add(section('Free-tier data integration'),el('div',{class:'card'},el('h3',{},'Optional bookmaker quotes'),el('p',{class:'note'},'The Odds API: '+(D.free_odds?.status||'not configured')+' · '+int(D.free_odds?.matched)+' additional moneylines and '+int(D.free_odds?.additional_market_quotes)+' BTTS/total quotes this run. Free plan only; capped at 350 local credits per month. No same-match combination prices are supplied.')));
 add(section('Public launch readiness'),el('div',{class:'card'},el('h3',{},'Noncommercial research preview'),el('p',{class:'note'},'No guaranteed win rate or betting advantage. Public provider interfaces can fail and their redistribution rights must be confirmed before commercial operation. GitHub Pages has commercial-hosting restrictions. This site stores notification read status locally and makes public score requests directly to providers.'),el('a',{class:'source-link',href:'https://github.com/goldenson001/matchmetric-ai/blob/main/docs/public-readiness.md',target:'_blank',rel:'noopener noreferrer'},'Audit findings and launch checklist')));
 add(section('Schedule'),el('div',{class:'card'},el('h3',{},'Independent automation'),el('p',{class:'note'},'Runs at 00:07, 00:37, and hourly thereafter through GitHub Actions, Europe/Brussels time. Hourly checks increase the opportunities to observe official provider-reported starting elevens. The first run targets publication by 00:30; runner delays or source failures can delay it. Evening runs also archive early next-day fixtures before kickoff. No ChatGPT session is needed. Issued forecasts remain unchanged; newly verified fixtures and new pre-kickoff forecasts can be added during the day. Live score observations refresh independently in your browser about every minute while this page is visible; confirmed final results are archived by scheduled runs.'),el('a',{class:'source-link',href:'https://github.com/goldenson001/matchmetric-ai',target:'_blank',rel:'noopener noreferrer'},'Source repository')));
}
function outcome(m,o){return el('div',{class:'outcome'},el('span',{},o.label+(m.actual===o.id?' ✓':'')),el('span',{},fmt(o.p)),bar(o.p))}
function marketGroup(m,markets,title,experimental=false,options={}){
 if(!markets.length)return null;
 const picked=MatchFavorites.favorite(markets,options);
 if(!picked)return null;
 const {market:x,outcome:o}=picked,v=liveFor(m);
 const resolved=!experimental&&v.state==='final'&&Number.isInteger(v.home)&&Number.isInteger(v.away)?{...x,actual:MatchLive.actual(x,v.home,v.away)}:x;
 const fav=el('div',{class:'favorite-head'},el('div',{},el('strong',{},title),el('span',{class:'label'},x.label+' · '+o.label)),el('div',{},el('strong',{class:'pnum'},fmt(o.p)),resolved.actual!=null?badge(resolved.actual===o.id?'Won':'Lost',resolved.actual===o.id?'':'lost'):null));
 const details=el('details',{},el('summary',{},'All '+markets.length+' markets and outcomes'),el('div',{class:'markets'},markets.map(item=>{
  const result=!experimental&&v.state==='final'&&Number.isInteger(v.home)&&Number.isInteger(v.away)?{...item,actual:MatchLive.actual(item,v.home,v.away)}:item;
  const sorted=[...item.outcomes].sort((a,b)=>b.p-a.p),card=el('div',{class:'market'},el('h3',{},item.label),sorted.map(y=>outcome(result,y)));
  return card;
 })));
 return el('div',{class:'card favorite-card'},fav,experimental?el('p',{class:'small'},'Research estimate'+(x.evidence?' · '+(x.evidence.starts?x.evidence.starts+' previous starts':x.evidence.home_n+' / '+x.evidence.away_n+' team games'):'')):null,details);
}
function marketExplorer(m){
 const base=m.markets||[],extra=m.expanded_markets||[],root=el('div',{class:'market-explorer'});
 const group=(title,rows,exp=false,opts={})=>{const node=marketGroup(m,rows,title,exp,opts);if(node)root.append(node);};
 const starts=(xs,p)=>xs.filter(x=>x.id.startsWith(p));
 if(m.sport==='football'){
  group('Full-time result',base.filter(x=>x.id==='result'));
  group('Double chance',starts(base,'dc_'),false,{affirmative:true});
  group('Both teams to score',base.filter(x=>x.id==='btts'));
  group('Goals · 2.5 line',starts(base,'total_'),false,{reference:2.5});
  group('Home team goals',starts(base,'home_goals_'),false,{reference:1.5});
  group('Away team goals',starts(base,'away_goals_'),false,{reference:1.5});
  group('Handicap',starts(base,'handicap_'),false,{reference:0});
  group('Correct score',base.filter(x=>x.id==='correct_score'),false,{exclude:['other']});
  group('BTTS + win',base.filter(x=>x.id==='result_btts').map(x=>({...x,outcomes:x.outcomes.filter(o=>['home_yes','away_yes'].includes(o.id))})));
  group('Result + BTTS',base.filter(x=>x.id==='result_btts'));
  group('BTTS + double chance',extra.filter(x=>x.id.startsWith('ext_dc_')&&x.id.endsWith('_btts_yes')),true,{affirmative:true});
  group('BTTS + over 2.5',extra.filter(x=>x.id==='ext_btts_yes_over_2.5'),true,{affirmative:true});
  group('Result + goals',starts(extra,'ext_result_'),true,{affirmative:true,filter:x=>x.id.endsWith('_2.5')});
  group('Other goal combinations, clean sheets & winning margin',extra.filter(x=>x.method==='score-matrix'),true,{affirmative:true,filter:x=>/clean_sheet|win_to_nil|win_by_2plus|odd_goals/.test(x.id)});
  const families=[['half','Half-time'],['second_half','Second half'],['htft','Half-time / full-time'],['corners','Corners',9.5],['shots','Shots',23.5],['target','Shots on target',7.5],['yellow','Yellow cards',4.5],['red','Red cards',0.5],['fouls','Fouls',23.5],['offsides','Offsides',2.5]];
  const unavailable=[];
  for(const [k,label,reference] of families){const ms=extra.filter(x=>x.stat_kind===k);if(ms.length)group(label,ms,true,reference!==undefined?{reference,filter:x=>x.id.includes('_total_')}:{filter:x=>x.id.endsWith('_result')});else unavailable.push(label);}
  const cornerCombos=starts(extra,'stat_corners_combo_');if(cornerCombos.length)group('Corner combinations',cornerCombos,true,{affirmative:true});
  const props=extra.filter(x=>x.player_kind);
  for(const [k,label] of [['goal','Player to score'],['assist','Player to assist'],['goal_or_assist','Player to score or assist'],['target','Player shots on target'],['target_2','Player 2+ shots on target']]){
   const ms=props.filter(x=>x.player_kind===k);if(ms.length)group(label,ms,true,{affirmative:true});else unavailable.push(label);
  }
  if(!base.length)unavailable.unshift('Full-time result, double chance, BTTS, goal totals, correct score, score combinations');
  if(unavailable.length)root.append(el('details',{class:'card'},el('summary',{},unavailable.length+' sections awaiting evidence'),el('p',{class:'note'},'Not forecast where sufficient pre-match history or reported starters could not be verified.'),unavailable.map(label=>el('div',{class:'coverage-row'},el('strong',{},label),badge('Unavailable','warn')))));
 }else{
  group('Game winner',base.filter(x=>x.id==='result'));
  group('Game total',starts(base,'total_'),false,{reference:Number.isFinite(m.context?.home_mu)&&Number.isFinite(m.context?.away_mu)?m.context.home_mu+m.context.away_mu:null});
  group('Spread',starts(base,'spread_'),false,{reference:0});
  group('Home team total',starts(base,'home_points_'));
  group('Away team total',starts(base,'away_points_'));
 }
 // Every published market remains accessible, including non-favourite groups.
 root.append(el('details',{class:'card'},el('summary',{},'Complete market library ('+(base.length+extra.length)+')'),[...base,...extra].map(x=>el('div',{class:'market'},el('h3',{},x.label),x.outcomes.map(o=>outcome(x,o))))));
 return root;
}

function showMatch(m){
 $('dialog-title').textContent='Match analysis';
 selectedMatch=MatchLive.key(m);const body=$('detailbody');body.replaceChildren();
 body.append(el('div',{class:'matchhero'},el('span',{class:'eyebrow'},SPORT[m.sport]+' · '+m.league_name),el('h2',{},m.home+' vs '+m.away),el('p',{},date(m.start)+' · '+clock(m.start)+' Brussels'),scoreBoard(m)));
 if(!m.markets){body.append(historyBlocks(m,true),historySources(m),empty('Forecast unavailable',m.reason||'Insufficient historical evidence.'),marketExplorer(m));if(m.source_url)body.append(el('a',{class:'source-link',href:m.source_url,target:'_blank',rel:'noopener noreferrer'},'Fixture source'));if(!dialog.open)dialog.showModal();return}
 const c=m.context;
 body.append(historyBlocks(m,true),historySources(m));
 body.append(el('div',{class:'detailsgrid'},metric('Expected home score',c.home_mu,'Model estimate'),metric('Expected away score',c.away_mu,'Model estimate'),metric('Model H2H sample',int(c.h2h_count),int(c.league_matches)+' prior league games')));
 body.append(el('div',{class:'card'},el('h3',{},'Model evidence'),el('p',{class:'note'},'Forecast locked '+clock(m.forecast_at)+' Brussels · '+m.model+' model (v'+(m.model_version||'1.0.0')+') · '+c.home_matches+' home-team and '+c.away_matches+' away-team historical matches. Holdout: '+m.validation.holdout+' markets.'),el('a',{class:'source-link',href:m.source_url,target:'_blank',rel:'noopener noreferrer'},'View fixture source')));
 if(m.current_fixture_verified===false&&!m.settled)body.append(el('div',{class:'banner'},'Frozen forecast; this fixture was not confirmed in the latest provider response. Not eligible for new parlays.'));
 body.append(section('One favourite per market section'),el('p',{class:'footnote'},'Top model probability at a representative line; expand any section for details. Favourites are not guaranteed outcomes or necessarily good value.'));
 body.append(marketExplorer(m));
 if(m.builder)body.append(builderDetail(m));
 const availability=m.availability_observations||[];
 if(availability.length)body.append(section('Observed player availability'),el('div',{class:'card coverage-list'},availability.map(v=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},v.source),el('p',{class:'note'},v.note),el('span',{class:'label'},'Observed '+clock(v.observed_at))),el('strong',{},v.starter_counts?'Starters: '+v.starter_counts.home+' / '+v.starter_counts.away:Object.entries(v.team_report_counts||{}).map(([team,c])=>team+': '+Object.entries(c).map(([k,n])=>n+' '+k).join(', ')).join(' · '))))));
 body.append(section('News & prices'),el('div',{class:'card'},m.news_flag?el('div',{class:'banner'},'An injury or suspension-related headline was detected; excluded from parlay selection pending verification.'):null,(m.news||[]).length?el('ul',{class:'newslist'},m.news.map(n=>el('li',{},el('a',{href:n.url,target:'_blank',rel:'noopener noreferrer'},n.headline),' · '+n.source))):el('p',{class:'note'},'No team-matched headlines were returned. This does not establish that no injury/news exists.'),m.quote?el('p',{class:'note'},m.quote.provider+' · '+Object.entries(m.quote.prices).map(([k,v])=>k+': '+v.decimal).join(' · ')+(m.quote.observed_at?' · Updated '+clock(m.quote.observed_at):' · Source update time unknown')):el('p',{class:'note'},'No verified provider-reported moneyline price was returned.')),el('p',{class:'footnote'},'Additional statistical research is issued only from verified pre-match evidence; player probabilities are conditional on provider-reported starting elevens. Experimental markets are not eligible for automated parlays.'));
 if(!dialog.open)dialog.showModal();
}
function builderDetail(m){
 const b=m.builder,v=liveFor(m),items=b.combinations.map(c=>v.state==='final'&&Number.isInteger(v.home)&&Number.isInteger(v.away)?{...c,actual:c.components.every(x=>MatchLive.actual({id:x.market_id,line:x.line},v.home,v.away)===x.outcome_id)}:c).sort((a,b)=>b.p-a.p);
 return el('details',{class:'card',style:'margin-top:13px'},el('summary',{},'Bet-builder favourite: '+(items[0]?items[0].components.map(x=>x.label).join(' + ')+' · '+fmt(items[0].p):'Unavailable')+' · View '+items.length+' combinations'),
 el('p',{class:'note'},'Locked '+clock(b.forecast_at)+' Brussels · model '+b.model_version+' · joint score probabilities. Fair decimal is 1 ÷ probability; it is not a quoted betting price.'),
 el('div',{class:'coverage-list'},items.map(c=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},c.components.map(x=>x.label).join(' + ')),el('span',{class:'label'},c.qualification?int(c.qualification.n)+' relevant observations · '+fmt(c.qualification.observed)+' observed · '+(c.qualification.source||'holdout'):int(c.validation?.n)+' rolling holdout matches · not qualified')),el('div',{},el('strong',{},fmt(c.p)),el('span',{class:'label'},c.fair_decimal?'Fair '+c.fair_decimal:'Unavailable'),c.actual===true?badge('Won'):c.actual===false?badge('Lost','lost'):null)))));
}
const COMBO_GROUPS={
 win:['result:home+btts:yes','result:away+btts:yes'],
 dc:['dc_1X:yes+btts:yes','dc_X2:yes+btts:yes','dc_12:yes+btts:yes'],
 over:['btts:yes+total_2.5:yes']
};
function combinations(){
 add(heading('BTTS combinations','Every modeled football candidate, including lower-confidence outcomes. Joint probabilities, not bookmaker prices.'),warning()||el('span',{}));
 add(section('BTTS + win parlays'),el('div',{class:'panels'},(D.btts_win_parlays||[]).map(parlayCard)),el('p',{class:'footnote'},'Experimental two-match tickets; only home-win or away-win with both scoring. Up to three non-overlapping tickets; no ticket is forced. Separate series may reuse a fixture.'));
 const group=el('select',{'aria-label':'Combination market'},[['all','All combinations'],['win','BTTS + win'],['dc','BTTS + double chance'],['over','BTTS + over 2.5']].map(([k,v])=>el('option',{value:k},v)));
 const q=el('input',{type:'search',placeholder:'Search teams or leagues','aria-label':'Search combination candidates'});
 const mode=el('select',{'aria-label':'Evidence filter'},[['all','All probabilities'],['qualified','Evidence passed'],['unqualified','Insufficient evidence']].map(([k,v])=>el('option',{value:k},v)));
 const all=el('select',{'aria-label':'Display mode'},el('option',{value:'favorites'},'Favourites only'),el('option',{value:'all'},'All outcomes'));
 const results=el('div',{});add(section('Football candidates'),el('div',{class:'searchbar'},group,mode,all,q),results);
 function show(){
  const keys=group.value==='all'?Object.values(COMBO_GROUPS).flat():COMBO_GROUPS[group.value];
  const rows=[];let missing=0;
  for(const m of [...D.matches,...D.unavailable].filter(m=>m.sport==='football')){
   if(q.value&&!((m.home+' '+m.away+' '+m.league_name).toLowerCase().includes(q.value.toLowerCase())))continue;
   for(const k of keys){
    const c=m.builder?.combinations.find(c=>c.id===k);
    if(!c){missing++;continue}
    const qualified=!!c.qualification&&m.builder.validation_protocol==='three-way-purged-v1'&&!m.settled&&!m.inactive&&m.current_fixture_verified!==false&&!m.news_flag&&Date.parse(m.start)>Date.now()&&Math.min(m.builder.context.home_matches,m.builder.context.away_matches)>=7;
    if(mode.value==='qualified'&&!qualified||mode.value==='unqualified'&&qualified)continue;
    rows.push({m,c,qualified});
   }
  }
  rows.sort((a,b)=>b.c.p-a.c.p||a.m.start.localeCompare(b.m.start));
  if(all.value==='favorites'){const seen=new Set();for(let i=0;i<rows.length;){const r=rows[i],family=Object.keys(COMBO_GROUPS).find(k=>COMBO_GROUPS[k].includes(r.c.id));const key=MatchLive.key(r.m)+':'+family;if(seen.has(key))rows.splice(i,1);else{seen.add(key);i++;}}}
  results.replaceChildren(el('p',{class:'footnote'},int(rows.length)+' modeled outcomes · '+int(missing)+' requested fixture/outcome pairs unavailable (not estimated)'));
  if(!rows.length)results.append(empty('No matching combination predictions','Adjust the evidence filter or wait for sufficient fixture history.'));
  else results.append(el('div',{class:'card coverage-list'},rows.map(({m,c,qualified})=>el('div',{class:'coverage-row'},el('div',{},el('strong',{},m.home+' vs '+m.away),el('span',{class:'label'},m.league_name+' · '+clock(m.start)),el('span',{class:'label'},c.components.map(x=>x.label).join(' + ')),el('button',{class:'chip',on:{click:()=>showMatch(m)},type:'button'},'Match details')),el('div',{},el('strong',{},fmt(c.p)),el('span',{class:'label'},c.fair_decimal?'Model fair '+c.fair_decimal:'Fair odds unavailable'),c.actual===true?badge('Won'):c.actual===false?badge('Lost','lost'):badge(qualified?'Evidence passed':'Not qualified',qualified?'':'warn'),c.qualification?el('span',{class:'label'},int(c.qualification.n)+' observations · '+(c.qualification.source||'holdout')):null)))));
 }
 for(const x of [group,mode,all,q])x.addEventListener(x===q?'input':'change',show);show();
}
function corners(){
 add(heading('Corner combo mega parlay','Research forecasts based on actual historical corner pairs, not inferred from goals.'),warning()||el('span',{}));
 const cards=D.corner_parlays||[];
 add(el('div',{class:'panels'},cards.length?cards.map(parlayCard):empty('Awaiting corner research','The next verified pipeline run will evaluate five to eight unique fixtures.')));
 add(el('p',{class:'footnote'},'Each combination is calculated jointly from historical corner counts. Across fixtures the product is an independence estimate, not a proven ticket win rate. Corner combination bookmaker odds are unavailable. This high-risk research ticket is kept separate from standard parlays. Missing official corner counts keep legs pending.'));
 const candidates=(D.matches||[]).flatMap(m=>{const ms=(m.expanded_markets||[]).filter(x=>x.id.startsWith('stat_corners_combo_'));const f=MatchFavorites.favorite(ms,{affirmative:true});return f?[{m,f}]:[]});
 add(section('Favourite corner combination per match'),candidates.length?el('div',{class:'matchlist'},candidates.map(({m,f})=>el('button',{class:'match',type:'button',on:{click:()=>showMatch(m)}},el('div',{class:'matchtime'},clock(m.start),el('small',{},m.league_name)),el('div',{class:'teams'},m.home+' vs '+m.away),el('div',{},f.market.label,el('small',{},fmt(f.outcome.p)))))):empty('No corner combinations recorded','Only pre-kickoff forecasts with sufficient recent corner data are shown.'));
}
function builders(){
 add(heading('Bet-builder parlays','Football same-match combinations calculated together, not as independent picks.'),warning()||el('span',{}));
 const cards=D.builder_parlays||[];
 if(cards.length)add(el('div',{class:'panels'},cards.map(parlayCard)));
 else add(empty('No builder tickets yet','The next pipeline run will evaluate current fixtures.'));
 add(el('p',{class:'footnote'},'Different match combinations use an independence estimate. Same-game bookmaker quotes are unavailable; higher fair odds imply lower modeled success, not an easier win. No selections are invented to reach a target price.'));
 add(section('Individual match combinations'));
 const items=(D.matches||[]).filter(m=>m.builder);
 if(items.length)add(el('div',{class:'matchlist'},items.map(m=>el('button',{class:'match',type:'button',on:{click:()=>showMatch(m)}},el('div',{class:'matchtime'},clock(m.start),el('small',{},m.league_name)),el('div',{class:'teams'},el('span',{},m.home),el('span',{},m.away)),el('div',{class:'matchpick'},el('strong',{},m.builder.combinations.length+' combinations'),el('span',{},'View joint estimates')),el('div',{class:'pnum'},'→')))));
 else add(empty('No football builder forecasts','Only fixtures with sufficient score history can be modeled. Other sports require a separately validated joint distribution.'));
 add(section('Builder history','#archive','All archived forecasts'));
}
async function fetchArchiveDay(day){
 if(!/^\d{4}-\d{2}-\d{2}$/.test(day||''))throw Error('Invalid archive date');
 const ctl=new AbortController(),timeout=setTimeout(()=>ctl.abort(),20000);
 try{
  const r=await fetch('data/archive/'+day+'.json.gz?ts='+Date.now(),{cache:'no-store',signal:ctl.signal});if(!r.ok)throw Error('Archive unavailable');
  const buf=await r.arrayBuffer(),bytes=new Uint8Array(buf);
  const raw=bytes[0]===31&&bytes[1]===139?await new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'))).text():new TextDecoder().decode(buf);
  const data=JSON.parse(raw);if(data.date!==day||!Array.isArray(data.matches)||!Array.isArray(data.parlays))throw Error('Invalid archive');
  return data;
 }finally{clearTimeout(timeout)}
}
let archiveToken=0;
async function archive(){
 const token=++archiveToken;
 add(heading('Forecast archive','Every retained published match, standard parlay and bet-builder ticket, organized by date.'));
 const root=el('div',{id:'archive-content'},el('p',{class:'note'},'Loading archive index…'));add(root);
 try{
  const res=await fetch('data/archive/index.json?ts='+Date.now(),{cache:'no-store'});if(!res.ok)throw Error('Archive index unavailable');
  const idx=await res.json();if(token!==archiveToken||location.hash!=='#archive')return;
  root.replaceChildren(el('div',{class:'metrics'},metric('Archived matches',int(idx.total_matches),'All-time locked forecasts'),metric('Archived tickets',int(idx.total_parlays),'Standard and same-game'),metric('Days recorded',int(idx.days.length),'No automatic forecast deletion')));
  if(!idx.days.length){root.append(empty('Archive empty','No forecasts have been published.'));return;}
  const select=el('select',{'aria-label':'Archive date'},idx.days.map(x=>el('option',{value:x.date},x.date+' · '+x.matches+' matches · '+x.parlays+' tickets')));
  const filter=el('select',{'aria-label':'Archive status'},[['all','All statuses'],['settled','Settled'],['pending','Pending'],['void','Void']].map(([k,v])=>el('option',{value:k},v)));
  const query=el('input',{type:'search',placeholder:'Search teams or leagues','aria-label':'Search archived matches'});
  const results=el('div',{});root.append(el('div',{class:'searchbar'},select,filter,query),results);
  let snapshot=null,serial=0;
  function show(){
   if(!snapshot)return;const q=query.value.toLowerCase(),status=filter.value;
   const rows=snapshot.matches.filter(r=>(status==='all'||status===(r.settled?'settled':r.inactive?'void':'pending'))&&(!q||(r.home+' '+r.away+' '+r.league_name).toLowerCase().includes(q)));
   results.replaceChildren(section('Archived match forecasts'),el('p',{class:'footnote'},rows.length+' of '+snapshot.matches.length+' matches · select to see every outcome and final result'),rows.length?el('div',{class:'matchlist'},rows.map(matchRow)):empty('No matching archived matches','Change filters to see other archived events.'),section('Archived tickets'),snapshot.parlays.length?el('div',{class:'panels'},snapshot.parlays.map(parlayCard)):empty('No tickets published','No qualifying parlay was recorded for this date.'));
  }
  async function getDay(){
   const request=++serial;const day=select.value;if(!/^\d{4}-\d{2}-\d{2}$/.test(day))return;
   results.replaceChildren(el('p',{class:'note'},'Loading '+day+'…'));
   try{
    const data=await fetchArchiveDay(day);if(request!==serial||token!==archiveToken||location.hash!=='#archive')return;snapshot=data;show();
   }catch(e){if(request===serial)results.replaceChildren(empty('Archive date unavailable','Could not load or decompress this archive. Retry refresh with a modern browser.'))}
  }
  select.addEventListener('change',getDay);filter.addEventListener('change',show);query.addEventListener('input',show);await getDay();
 }catch(e){if(token===archiveToken)root.replaceChildren(empty('Archive not yet available','Wait for the next successful pipeline run.'))}
}
let noticeSerial=0;
const alertRoutes=new Set(['matches','parlays','builders','combinations','corners','archive']);
function notices(){
 return [...(D?.notifications||[]),...liveNotices.values()].filter(e=>e&&typeof e.id==='string'&&typeof e.observed_at==='string').sort((a,b)=>Date.parse(b.observed_at)-Date.parse(a.observed_at)).slice(0,200);
}
function alertCount(){
 const count=notices().filter(e=>!seenNotices.has(e.id)).length,btn=$('alert-button');
 btn.textContent=count?'🔔 '+Math.min(count,99)+(count>99?'+':''):'🔔';
 btn.setAttribute('aria-label',count+' unread notifications');btn.title='Notifications';
}
function rememberRead(ids){
 for(const id of ids)seenNotices.add(id);
 try{localStorage.setItem('matchmetric-read-alerts',JSON.stringify([...seenNotices].slice(-400)))}catch{}
 alertCount();
}
function markRead(){rememberRead(notices().map(e=>e.id));if(location.hash==='#alerts')render()}
function ticketMatches(t,r){
 return t.date===r.date&&t.generated_at===r.generated_at&&(t.kind||'standard')===r.kind&&t.tier===r.tier&&(t.slot||1)===r.slot&&(t.minimum_quoted_decimal??null)===(r.minimum_quoted_decimal??null);
}
async function openNotice(e){
 rememberRead([e.id]);selectedMatch=null;const serial=++noticeSerial;
 $('dialog-title').textContent='Notification details';const body=$('detailbody');
 body.replaceChildren(el('div',{class:'card'},el('h2',{},e.title),el('p',{},e.detail),el('p',{class:'note'},date(e.observed_at)+' · '+clock(e.observed_at)+' Brussels')));
 if(!dialog.open)dialog.showModal();
 const r=e.record;
 if(!r){if(alertRoutes.has(e.route))body.append(el('a',{class:'source-link',href:'#'+e.route,on:{click:()=>dialog.close()}},'Open related section'));return}
 const current=r.type==='match'?[...D.matches,...D.unavailable].find(x=>MatchLive.key(x)===r.key):r.type==='ticket'?(D.history_parlays||[]).find(x=>ticketMatches(x,r)):null;
 const display=record=>{if(r.type==='match')showMatch(record);else body.append(parlayCard(record))};
 if(current){display(current);return}
 const loading=el('p',{class:'note'},'Loading the exact archived record…');body.append(loading);
 try{
  const saved=await fetchArchiveDay(r.date);
  if(serial!==noticeSerial||!dialog.open||location.hash!=='#alerts')return;
  const record=r.type==='match'?saved.matches.find(x=>MatchLive.key(x)===r.key):r.type==='ticket'?saved.parlays.find(x=>ticketMatches(x,r)):null;
  loading.remove();if(record)display(record);else body.append(el('p',{class:'note'},'No exact archived record was found. The original notification is retained.'));
 }catch{if(serial===noticeSerial&&dialog.open)loading.textContent='Archived details unavailable. The original notification is retained.'}
}
function alerts(){
 const entries=notices();
 add(heading('Notifications','Published forecasts, recorded settlements, and provisional score changes while this page is open.'),warning()||el('span',{}));
 add(el('div',{class:'card inline'},el('div',{},el('strong',{},entries.filter(e=>!seenNotices.has(e.id)).length+' unread updates'),el('p',{class:'small'},'Read status stays on this browser. No account or personal contact information is collected.')),el('button',{class:'btn',type:'button',on:{click:markRead}},'Mark all read')));
 add(el('div',{class:'card coverage-list'},entries.length?entries.map(e=>el('div',{class:'coverage-row alert-row'},el('div',{},el('strong',{},e.title),el('p',{class:'small'},e.detail),el('small',{},date(e.observed_at)+' · '+clock(e.observed_at)+' Brussels')),el('div',{},badge(e.kind==='live_score'?'Provisional':e.kind==='match_final'?'Recorded score':seenNotices.has(e.id)?'Read':'New',e.kind==='live_score'?'warn':''),el('button',{class:'chip',type:'button',on:{click:()=>openNotice(e)}},'View details')))):empty('No notifications yet','Updates appear after the next verified publication or observed score change.')));
 add(el('p',{class:'footnote'},'Not live betting signals. Score observations can be delayed or corrected. Official result and ticket records follow the scheduled pipeline. Telegram delivery is optional and is activated by the site owner.'));
}
function recordLiveNotice(row,old,next){
 if(!old||!next||!['live','final'].includes(next.state)||!Number.isInteger(next.home)||!Number.isInteger(next.away))return;
 if(old.state===next.state&&old.home===next.home&&old.away===next.away)return;
 const key='live:'+MatchLive.key(row)+':'+next.state+':'+next.home+':'+next.away+':'+next.observed_at;
 liveNotices.set(key,{id:key,kind:'live_score',observed_at:next.observed_at,title:row.home+' '+next.home+' – '+next.away+' '+row.away,detail:next.state==='final'?'Provider reports final; awaiting archive verification.':'Provider score change; provisional.',route:'matches',record:{type:'match',key:MatchLive.key(row),date:D.date}});
 while(liveNotices.size>40)liveNotices.delete(liveNotices.keys().next().value);
}
function render(){
 if(!D)return;
 let tab=location.hash.slice(1)||'overview';
 if(!['overview','matches','parlays','builders','combinations','corners','archive','performance','sources','alerts'].includes(tab))tab='overview';
 document.querySelectorAll('nav a').forEach(a=>{a.classList.toggle('active',a.dataset.tab===tab);if(a.dataset.tab===tab)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current')});
 main.replaceChildren();
 ({overview,matches,parlays,builders,combinations,corners,archive,performance,sources,alerts})[tab]();
}
function updateVisibleScores(changed){
 if(!D||!changed.size)return;
 const rows=new Map([...D.matches,...D.unavailable].map(r=>[MatchLive.key(r),r]));
 document.querySelectorAll('[data-match-key]').forEach(node=>{
  const k=node.getAttribute('data-match-key');if(changed.has(k)&&rows.has(k))node.replaceWith(matchRow(rows.get(k)));
 });
 if(dialog.open&&selectedMatch&&changed.has(selectedMatch)&&rows.has(selectedMatch)){
  const scroll=$('detailbody').scrollTop;showMatch(rows.get(selectedMatch));$('detailbody').scrollTop=scroll;
 }
}
async function pollLive(){
 if(!D||liveBusy||document.hidden)return;
 liveBusy=true;
 const edition=D.date, groups=[...MatchLive.groups([...D.matches,...D.unavailable],Date.now())],changed=new Set();
 try{
  // Limited parallel requests; no secrets, no odds credits, no background polling in hidden tabs.
  for(let i=0;i<groups.length;i+=3){
   await Promise.all(groups.slice(i,i+3).map(async ([url,g])=>{
    try{
     const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),12000);
     let data;try{const res=await fetch(url,{signal:controller.signal,credentials:'omit',cache:'no-store'});if(!res.ok)return;data=await res.json()}finally{clearTimeout(timeout)}
     const events=g.type==='espn'?data.events:data;if(!Array.isArray(events)||D?.date!==edition)return;
     const now=Date.now();
     for(const row of g.rows){
      const matches=events.map(e=>g.type==='espn'?MatchLive.matchEspn(row,e,now):MatchLive.matchLiga(row,e,now)).filter(Boolean);
      if(matches.length!==1)continue;
      const k=MatchLive.key(row),old=liveScores.get(k),next=MatchLive.merge(old,matches[0]);
      if(next!==old){recordLiveNotice(row,old||row.live_status,next);liveScores.set(k,next);changed.add(k)}
     }
    }catch{/* Retain last observed score, never invent a result. */}
   }));
  }
 }finally{liveBusy=false;updateVisibleScores(changed);alertCount();if(changed.size&&location.hash==='#alerts'&&!dialog.open)render()}
}
async function load(auto=false){
 if(snapshotBusy)return;snapshotBusy=true;$('refresh').disabled=true;
 try{
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),20000);
  let x;try{const res=await fetch('data/dashboard.json',{cache:'no-cache',signal:controller.signal,credentials:'omit'});if(!res.ok)throw Error('HTTP '+res.status);x=await res.json()}finally{clearTimeout(timeout)}
  if(!x||x.schema!==1||!Array.isArray(x.matches)||!Array.isArray(x.unavailable)||!Array.isArray(x.coverage)||!Array.isArray(x.history_parlays)||!Number.isFinite(Date.parse(x.generated_at)))throw Error('Unsupported snapshot');
  if(D&&Date.parse(x.generated_at)<Date.parse(D.generated_at))throw Error('Older snapshot');
  const recovered=snapshotFailed;snapshotFailed=false;
  const same=D&&D.generated_at===x.generated_at&&D.date===x.date;
  if(D&&D.date!==x.date){liveScores.clear();liveNotices.clear();}
  D=x;alertCount();const stale=(Date.now()-Date.parse(x.generated_at))/3600000>8;const readiness=stale?'Stale snapshot':x.status==='ready'?'Source reporting':x.status==='partial'?'Partial coverage':x.status==='initializing'?'Awaiting data':'Source unavailable';
  $('status').className='statuspill '+(!stale&&x.status==='ready'?'ready':stale||x.status==='source_unavailable'?'unavailable':'');
  $('status').replaceChildren(el('i',{}),readiness);if(!auto||!same||recovered){if(auto&&!recovered&&location.hash==='#matches'&&$('results'))renderResults();else render()}
 }catch(e){const already=snapshotFailed;snapshotFailed=true;$('status').className='statuspill unavailable';$('status').replaceChildren(el('i',{}),D?'Refresh failed':'Unavailable');if(!D){main.replaceChildren(empty('Snapshot unavailable','The first deployment may still be running. Use refresh to check again.'));}else if(!already||!auto)render()}
 finally{snapshotBusy=false;$('refresh').disabled=false;pollLive()}
}
$('alert-button').addEventListener('click',()=>{location.hash='#alerts'});$('refresh').addEventListener('click',()=>load(false));$('close').addEventListener('click',()=>dialog.close());
dialog.addEventListener('close',()=>{noticeSerial++;selectedMatch=null;if(location.hash==='#alerts')render()});
dialog.addEventListener('click',e=>{if(e.target===dialog)dialog.close()});
window.addEventListener('hashchange',()=>{if(dialog.open)dialog.close();render();window.scrollTo(0,0)});
document.addEventListener('visibilitychange',()=>{if(!document.hidden){load(true);pollLive()}});
setInterval(pollLive,60000);setInterval(()=>{if(!document.hidden)load(true)},120000);load();
