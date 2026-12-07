const assert=require('node:assert/strict');
const R=require('./dist/research-links.js'),O=require('./dist/operation-review.js');
const a={id:'copper',symbol:'CU0',name:'沪铜'},universe=[a];
assert.ok(R.link({symbol:'CU0'},'铜',universe).includes('asset.html?id=copper#factors'));
assert.equal(R.link({symbol:'XX0'},'<无研究页>',universe),'&lt;无研究页&gt;');
assert.equal(R.link({asset_id:'copper'},'铜',universe),R.link(a,'铜',universe));
const missing=O.riskStrip({a,v:{}});for(const k of ['异动观察','PPO 柱动能','资金结构','近月月差'])assert.ok(missing.includes(k));
assert.match(missing,/蓄势：待核 \/ 当日：待核/);
const strip=O.riskStrip({a:{...a,unit:'元/吨',move_watch:{setup:{state:'未达临界'},move:{state:'向上已触及',active:true}}},v:{capital_reference:'跌价减仓 · 警惕继续追空',calendar_reference:'平水',calendar_spread:{status:'ok',spread:0}}});
for(const v of ['向上已触及','警惕继续追空','平水','0 元/吨'])assert.ok(strip.includes(v));
for(const [momentum,label,alert] of [[undefined,'待核',false],[{status:'unavailable',label:'上行动能减弱'},'待核',false],
  [{status:'clear',label:'未触发动能减弱'},'未触发动能减弱',false],[{status:'alert',label:'上行动能减弱'},'上行动能减弱',true],
  [{status:'alert',label:'下行动能减弱'},'下行动能减弱',true]]){
  const html=O.riskStrip({a,v:{risk_checks:{momentum}}});
  assert.ok(html.includes('<span class="risk-item'+(alert?' risk-flag':'')+'"><strong>PPO 柱动能</strong><span>'+label+'</span>'));
}
console.log('research navigation and four non-voting observations, including PPO alert, clear and unavailable, verified');
