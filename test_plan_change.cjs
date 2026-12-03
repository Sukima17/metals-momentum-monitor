// Isolated presentation checks. No network, portfolio writes or actual orders.
const assert = require('node:assert/strict');
const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const path = require('node:path');
const describe = runInNewContext(readFileSync(path.join(__dirname,'dist/allocation-review.js'),'utf8')+
  '\nallocationReview.planChange', {fmt:(v,d)=>v.toFixed(d)});
const prev={signal_date:'2026-12-01',target_lots:-8,target_weight:-.08,risk_adjusted_trend:-1.6,
  sizing_basis:{budget_pct:8,score:2.1,vol_multiplier:1,volatility_20d_pct:5,equity:1e7,margin_per_lot:1e5}};
const next={signal_date:'2026-12-02',target_lots:-4,risk_adjusted_trend:-1.2,
  sizing_basis:{budget_pct:4,score:1.3,vol_multiplier:.6,volatility_20d_pct:8,equity:1e7,margin_per_lot:1e5}};
const r={symbol:'T',signed_lots:-8,next_target_lots:-4,next_signal_date:next.signal_date,next_budget_pct:4,
  executed_plan:prev,frozen_plan:next,next_action_reason:'三票同向'};
const down=describe({},r);
assert.equal(down.label,'减空 4手');
for (const s of ['趋势转弱','波动控仓收紧','20日波动率升高']) assert.ok(down.headline.includes(s));
const capped=describe({},{...r,frozen_plan:{...next,sizing_basis:{...next.sizing_basis,budget_pct:8,margin_per_lot:2e5}}});
assert.ok(capped.headline.includes('每手保证金上升')&&!capped.headline.includes('趋势转弱'));
assert.ok(!describe({},{...r,executed_plan:{...prev,signal_date:next.signal_date}}).headline.includes('转弱'));
assert.equal(describe({},{...r,signed_lots:-4}).label,'持仓不变');
assert.equal(describe({},{...r,signed_lots:0,frozen_plan:null}).label,'待核');
assert.equal(describe({},{...r,next_target_lots:0,next_action_reason:'未取得两票同向',intraday_stop_touched:true}).headline,'方向未获两票同向');
const stopped=describe({stop_events:[{symbol:'T',date:next.signal_date,mode:'close_confirmed_pending_exit',side:-1,confirmed_close:103,stop_price:100}]},
  {...r,next_target_lots:0,stop_exit_scheduled:true,stop_triggered_date:next.signal_date});
assert.equal(stopped.headline,'收盘止损');
assert.ok(stopped.detail.includes('103.00 ≥ 止损线 100.00'));
assert.equal(describe({},{...r,next_target_lots:3}).label,'空转多');
console.log('Plan comparison checks passed');
