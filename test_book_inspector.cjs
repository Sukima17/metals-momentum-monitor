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
