const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const els=new Map(),el=id=>{if(!els.has(id))els.set(id,{id,hidden:false,innerHTML:'',textContent:''});return els.get(id)};
el('paper').children=['paperPhase','paperPhaseDetails','fundedMonthPaper','original'].map(el);
const state={},ctx=vm.createContext({document:{getElementById:el,querySelectorAll:()=>[]},location:{hash:'#paper'},
  fetch:async u=>({ok:true,json:async()=>u.startsWith('phase-audit')?state.proof:state.history})});
vm.runInContext(fs.readFileSync('./dist/paper-phase.js','utf8')+';globalThis.render=PaperPhase.render',ctx);
const tick=()=>new Promise(done=>setImmediate(done));
(async()=>{
  state.proof={source_time:'old',issues:['收盘待核']};assert(!ctx.render({paper_trading:{updated_at:'old'}}));await tick();
  assert.match(el('phaseAudit').textContent,/收盘待核/);assert(!el('original').hidden);assert(el('fundedMonthPaper').hidden);
  const d='2026-12-08',acct={symbol:'CU0',asset:'沪铜',signed_lots:0};
  const b={valid:true,equity:1200,initial:1200,fills:[],rolls:[],waits:[],stops:[],curve:[]};
  const p={phase:'delivery_month',phase_date:d,updated_at:'new',started_at:d,positions:[acct],individual_forced:{accounts:[acct]}};
  state.proof={source_time:'new'};state.history={...p,portfolio_book:b,individual_books:{CU:b},original_capital:{portfolio:1000,CU:1000}};
  assert(ctx.render({paper_trading:p}));await tick();assert(el('original').hidden);
  assert(!el('fundedMonthPaper').hidden);assert.match(el('fundedMonthPaper').innerHTML,/200 元（20%）/);
  el('phaseAccount').onchange({target:{value:'CU'}});assert.match(el('fundedMonthPaper').innerHTML,/value="CU" selected/);
  state.history.started_at='incorrect';assert(ctx.render({paper_trading:{...p,updated_at:'later'}}));await tick();
  assert.match(el('fundedMonthPaper').textContent,/版本不匹配/);console.log('month paper panel: blocked, funded, account switch, mismatch OK');
})().catch(e=>{console.error(e);process.exitCode=1});
