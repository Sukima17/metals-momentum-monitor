// Read-only presentation tests: fixtures never enter a book.
const assert=require('node:assert/strict');
const {keys,frozenWhy,freezeStamp,auditPrice}=require('./dist/book-inspector.js');
const dt='2026-12-11';
let f={signal_date:dt,execution_date:'2026-12-14',target_lots:0,reason:'价值评分未进入前6，组合空仓',votes:{technical:-1,method:-1,trend:-1}};
const r={signed_lots:-6,stop_exit_scheduled:false,frozen_plan:f};
assert.match(frozenWhy(keys[0],r),/三票同空.*未进前 6.*不是反手或止损/);
assert.match(frozenWhy(keys[0],{...r,stop_exit_scheduled:true}),/收盘确认触发止损/);
assert.equal(frozenWhy(keys[0],{...r,frozen_plan:null}),'目标未冻结');
for(const [key,label] of [[keys[1],'TSMOM'],[keys[2],'四法：3多/1空/0中']]){
  const row={...r,frozen_plan:{...f,target_lots:5,reason:label,votes:{model:key,side:1,day:dt,label}}};
  assert.ok(frozenWhy(key,row).includes(label));assert.ok(!frozenWhy(key,row).includes('三票'));
  assert.match(frozenWhy(key,{...row,frozen_plan:{...row.frozen_plan,votes:{...row.frozen_plan.votes,day:'2026-12-10'}}}),/未留存/);
}
assert.match(freezeStamp({positions:[r],frozen_at:'2026-12-11T17:46:59+08:00'}),/17:46:59.*2026-12-14/);
const bars=[{symbol:'CU0',daily_candles:[{date:dt,open:100}]}],t={symbol:'CU0',time:dt,execution_date:dt,price:101};
assert.match(auditPrice(t,bars),/不符/);assert.match(auditPrice({...t,price:100},bars),/一致/);
assert.match(auditPrice({...t,execution_date:null},bars),/未留执行日/);assert.match(auditPrice(t,[]),/未取得/);
console.log('Frozen rationale and price provenance verified.');

// The three panels must not read a sibling's positions or promote a trial into a plan.
global.DecisionDates=require('./dist/decision-dates.js');
const {accountView}=require('./dist/book-inspector.js');
const stamp='2026-12-11T17:46:59+08:00',due='2026-12-14',sym='CU0';
const receipt={current_equity:10000000,principal:10000000,positions:[],plans:[]};
const manifest={book_day:dt,status:'active',accounts:{original:receipt,[keys[1]]:receipt,[keys[2]]:receipt}};
function wallet(held,target,key){
  return {book_day:dt,next_session:due,frozen_at:stamp,freeze_status:'frozen',positions:[{
    symbol:sym,signed_lots:held,frozen_plan:{signal_date:dt,execution_date:due,target_lots:target,
      recorded_at:stamp,target_weight:0,votes:{model:key,day:dt}},next_target_lots:999}]};
}
const hist={...wallet(-7,0,keys[0]),scope:[{name:'铜',symbol:sym}],selective_challengers:{
  [keys[1]]:wallet(3,6,keys[1]),[keys[2]]:wallet(-2,-4,keys[2])}};
for(const [i,held,n] of [[0,-7,0],[1,3,6],[2,-2,-4]]){
  const v=accountView(keys[i],hist,manifest).positions[0];
  assert.deepEqual([v.signed_lots,v.next_target_lots],[held,n]);
}
const broken=structuredClone(hist);
broken.positions[0].frozen_plan.recorded_at='2026-12-11T22:54:45+08:00';
const bad=accountView(keys[0],broken,manifest).positions[0];
assert.equal(bad.next_target_lots,null);
assert.equal(bad.planUnverified,true);
broken.positions[0].frozen_plan=null;
const absent=accountView(keys[0],broken,manifest).positions[0];
assert.equal(absent.next_target_lots,null);
assert.equal(absent.planUnverified,false);
const unopened=accountView(keys[2],{...hist,selective_challengers:{}},{...manifest,status:'awaiting_common_close'});
assert.equal(unopened.viewState,'opening');
assert.deepEqual([unopened.positions[0].signed_lots,unopened.positions[0].next_target_lots,unopened.daily_history.length],[0,null,0]);
console.log('Same wallet checks: frozen zero, missing, invalid timestamp, independent sizing and opening cash.');
