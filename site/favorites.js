/* Display-only: no forecasts or archived probabilities are changed. */
(function(root){
'use strict';
function favorite(markets,{reference=null,affirmative=false,filter=null,exclude=[]}={}){
 let eligible=(markets||[]).filter(m=>!filter||filter(m));
 if(reference!==null){
  const lines=eligible.filter(m=>Number.isFinite(m.line));
  if(lines.length){const distance=Math.min(...lines.map(m=>Math.abs(m.line-reference)));eligible=lines.filter(m=>Math.abs(m.line-reference)===distance);}
 }
 const options=eligible.flatMap(m=>(m.outcomes||[]).filter(o=>!exclude.includes(o.id)&&Number.isFinite(o.p)&&o.p>=0&&o.p<=1&&(!(affirmative||m.id.startsWith('dc_'))||o.id==='yes')).map(o=>({market:m,outcome:o})));
 return options.sort((a,b)=>b.outcome.p-a.outcome.p||a.market.id.localeCompare(b.market.id)||a.outcome.id.localeCompare(b.outcome.id))[0]||null;
}
const API={favorite};if(typeof module!=='undefined'&&module.exports)module.exports=API;else root.MatchFavorites=API;
})(typeof globalThis!=='undefined'?globalThis:this);
