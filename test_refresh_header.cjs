const assert=require('node:assert/strict'),feed=require('./dist/price-feed.js'),ui=require('./dist/refresh-health.js');
const d={generated_at:'2026-01-15T09:01:00+08:00',assets:[{symbol:'CU0',price:100,bar_time:'2026-01-15 09:05:00',daily_date:'2026-01-14'}]};
const f={schema:1,observed_at:'2026-01-15T10:25:00+08:00',rows:{CU0:{price:99,bar_time:'2026-01-14 14:00:00'}}};
feed.merge(d,f);assert.equal(d.price_updated_at,undefined);assert.equal(d.assets[0].price,100);
f.rows.CU0.bar_time='2026-01-15 09:15:00';feed.merge(d,f);assert.equal(d.price_updated_at,'2026-01-15T09:15:00+08:00');
assert.match(ui.items(d)[0][1],/09:15/);assert.match(ui.items(d)[1][1],/01-14/);
assert.equal(ui.items(d).find(x=>x[0]==='原盘盯市')[1],'待核');
assert.match(ui.items(d,Date.parse("2026-01-15T10:25:00+08:00"))[0][1],/休市或延迟/);
