// Regression from the 2026-12-15 public JM0 receipt. Pure UI, no network or ledger writes.
const assert = require('node:assert/strict');
const {html} = require('./dist/paper-health.js');
const day='2026-12-15', next='2026-12-16', at=day+'T17:06:19+08:00';
const book={phase:"continuous_main",book_day:day,updated_at:day+'T15:05:00+08:00',freeze_status:'frozen',next_session:next,frozen_at:at};
const row={symbol:'JM0',signed_lots:10,confirmed_date:day,stop_breached:true,
  stop_events:[{date:day,mode:'close_confirmed_pending_exit',side:1,lots:10,fill_price:null}],
  frozen_plan:{signal_date:day,execution_date:next,recorded_at:at,target_lots:-8}};
function receipt(x,b=book){
  const data={paper_trading:{...b,individual_forced:{accounts:[x]}}};
  return html(data).match(/<p>JM0[^]*?<\/p>/)?.[0]?.replace(/<[^>]*>/g,'')||'';
}
assert.match(receipt(row),/多10手 → 空仓/);
const {soloPlan} = require('./dist/decision-dates.js');
const project=(changes={},b=book)=>soloPlan({...row,...changes},b);
const original=JSON.stringify(row);
assert.match(receipt(row),/收盘止损优先.*原始试算.*空8手.*不执行/);
assert.equal(project().target,0);
assert.equal(project().raw,-8);
assert.equal(project().action,'待平多10手');
assert.equal(project({signed_lots:-3,stop_events:[{...row.stop_events[0],side:-1,lots:3}]}).action,'待平空3手');
assert.equal(project({stop_breached:false,stop_events:[],intraday_stop_touched:true}).target,-8);
assert.equal(project({stop_breached:false,stop_events:[],frozen_plan:{...row.frozen_plan,target_lots:0}}).target,0);
for(const changes of [{frozen_plan:null},{confirmed_date:'2026-12-14'},{stop_breached:false},{stop_events:[]},{signed_lots:0}]){
  assert.equal(project(changes).target,null);
}
assert.equal(project({}, {...book,freeze_status:'pending'}).target,null);
for(const change of [{lots:9},{side:-1},{date:'2026-12-14'},{fill_price:1300},{mode:'intraday_touch_unconfirmed'}]){
  assert.equal(project({stop_events:[{...row.stop_events[0],...change}]}).target,null);
}
assert.equal(project({stop_events:[{...row.stop_events[0],date:'2026-12-14'}],stop_breached:false}).target,-8);
assert.doesNotMatch(receipt({...row,frozen_plan:null}),/空仓|空8手/);
assert.equal(original,JSON.stringify(row));
console.log('Close-stop priority, missing/misaligned plans and immutability verified.');
