'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('site/app.js','utf8');
const sandbox={console,document:{getElementById:()=>({})},localStorage:{getItem:()=>null,setItem:()=>{}},
 location:{hash:'#alerts'},MatchLive:{key:x=>x.key}};
vm.createContext(sandbox);
// Load the actual application helpers without starting timers or fetching the dashboard.
vm.runInContext(source.slice(0,source.indexOf("$('alert-button').addEventListener('click'")),sandbox);
vm.runInContext(`
const testBody={items:[],replaceChildren(...v){this.items=v},append(...v){this.items.push(...v)}};
const testTitle={};const testMatch={key:'match1'};const testTicket={date:'2027-01-01',generated_at:'issued',kind:'standard',tier:'balanced',slot:1};
let shown=null,read=[],loads=0;
D={matches:[testMatch],unavailable:[],history_parlays:[testTicket]};
`,sandbox);
vm.runInContext(`
document.getElementById=id=>id==='detailbody'?testBody:testTitle;
dialog.open=false;dialog.showModal=()=>{dialog.open=true};
el=(tag,props,...children)=>({tag,props,children,remove(){}});
rememberRead=ids=>read.push(...ids);
showMatch=m=>{shown=m};
parlayCard=t=>({ticket:t});
fetchArchiveDay=async day=>{loads++;return {matches:[{key:'older'}],parlays:[]}};
`,sandbox);
(async()=>{
 await vm.runInContext(`openNotice({id:'a',title:'Match',detail:'Score',record:{type:'match',key:'match1',date:'2027-01-01'}})`,sandbox);
 assert.equal(vm.runInContext('shown.key',sandbox),'match1');assert.equal(sandbox.location.hash,'#alerts');
 await vm.runInContext(`openNotice({id:'b',title:'Archived',record:{type:'match',key:'older',date:'2026-12-31'}})`,sandbox);
 assert.equal(vm.runInContext('shown.key',sandbox),'older');assert.equal(vm.runInContext('loads',sandbox),1);
 await vm.runInContext(`openNotice({id:'c',title:'Ticket',record:{type:'ticket',date:'2027-01-01',generated_at:'issued',kind:'standard',tier:'balanced',slot:1}})`,sandbox);
 assert.equal(vm.runInContext('testBody.items.at(-1).ticket.tier',sandbox),'balanced');
 await vm.runInContext(`openNotice({id:'d',title:'Legacy',route:'matches'})`,sandbox);
 assert.equal(sandbox.location.hash,'#alerts');assert.equal(vm.runInContext('testBody.items.at(-1).props.href',sandbox),'#matches');
 assert.equal(vm.runInContext('read.length',sandbox),4);
 console.log('Notification current/archived match, ticket, legacy details and read-state assertions passed.');
})().catch(err=>{console.error(err);process.exitCode=1});
