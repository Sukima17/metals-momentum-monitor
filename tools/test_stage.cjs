// Exercise repeated reads on the same published snapshot without a market or account mutation.
const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict');
const day='2026-12-21',prev='2026-12-18',els={};
const asset=d=>({id:'copper',symbol:'CU0',name:'沪铜',daily_date:d,daily_close:10,daily_candles:[{date:d,close:10}]});
let data={generated_at:'base',assets:[asset(prev)],paper_trading:{scope:[{id:'copper'}],book_day:prev,positions:[]}};
let stage={schema:1,day,published_at:day+'T15:11:00+08:00',rows:{}};
const observation={symbol:'CU0',date:day,stage:'provisional',close:11,action:'观察偏空',main:{date:day,votes:[1,0,0,-1]}};
const ctx={methodObservation:()=>null,fmt:String,TradeLevels:{spreadCheck:()=>"",openingNote:()=>""},URL,location:new URL('https://sukima17.github.io/metals-momentum-monitor/'),ResearchLinks:{url:x=>x},
 document:{querySelector:s=>els[s]??={value:s==='#rdAction'?'全部':''},querySelectorAll:()=>[]},
 AbortSignal,fetch:async url=>({ok:true,json:async()=>url.startsWith('overview-close')?
 {snapshot:data.generated_at,rows:{copper:{date:data.assets[0].daily_date,action:'顺势做多'}}}:structuredClone(stage)})};
vm.runInNewContext(['decision-dates','overview-ui'].map(x=>fs.readFileSync(__dirname+'/../dist/'+x+'.js','utf8')).join('\n')+
 '\nDecisionDates.expected=()=>"2026-12-21";Date.now=()=>Date.parse("2026-12-21T16:00:00+08:00");this.review=OperationReview',ctx);
async function see(status,action){
 const before=JSON.stringify(data);
 await ctx.review.render(data);
 assert.equal(before,JSON.stringify(data));
 const html=els['#operationRows'].innerHTML;
 assert.ok(html.includes('data-freshness="'+status+'"'),status);
 assert.ok(html.includes(action));return html;
}
(async()=>{
 stage.rows.copper={...observation,symbol:'AL0'};
 await see('previous','顺势做多');
 stage.rows.copper=observation;
 const html=await see('provisional','收盘初判');
 assert.ok(!html.includes('顺势做多'));
 assert.match(els['#operationDate'].textContent,/今日研究 1\/1.*收盘初判 1.*整批待确认/);
 assert.doesNotMatch(els['#operationDate'].textContent,/最新确认 0/);
 stage={...stage,published_at:day+'T15:25:00+08:00',rows:{copper:{...observation,stage:'individual'}}};
 await see('individual','单品种确认');
 stage.rows.copper=observation;
 await see('individual','单品种确认');
 data={...data,generated_at:'final',assets:[asset(day)]};
 await see('current','最新确认');
 console.log('PASS: old → preliminary → individual → official, no mutation');
})().catch(e=>{console.error(e);process.exitCode=1});
