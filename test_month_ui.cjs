// Optional local browser check of the exported report; no network or filesystem writes.
const assert=require('node:assert/strict'),path=require('node:path'),{pathToFileURL}=require('node:url');
const {chromium}=require('playwright'),d=require('./dist/month-shadow-data.json');
(async()=>{const b=await chromium.launch({channel:'msedge',headless:true});try{
 const p=await b.newPage({viewport:{width:1440,height:950}}),errors=[];
 p.on('pageerror',e=>errors.push(e.message));await p.goto(pathToFileURL(path.join(__dirname,'分月对照账-离线审阅.html')).href);
 await p.waitForSelector('#account option',{state:'attached'});assert.equal(await p.locator('#account option').count(),21);
 for(const mode of ['strict','indicative']){await p.selectOption('#mode',mode);
 for(const a of ['portfolio',...Object.keys(d.roots)]){await p.selectOption('#account',a);assert.equal(await p.locator('#positions table tbody tr').count(),a==='portfolio'?13:1);
 assert.equal(await p.locator('#rolls tbody tr').count(),d.results[mode][a].books.model.rolls.length);}}
 await p.selectOption('#account','CU');await p.setViewportSize({width:390,height:844});
 assert.ok(await p.evaluate(()=>document.body.scrollWidth<=innerWidth+1));assert.ok((await p.locator('#rolls').innerText()).includes('CU2702'));
 await p.selectOption('#side','control');assert.equal(await p.locator('#fills tbody tr').count(),d.results.indicative.CU.books.control.fills.length);
 await p.selectOption('#mode','strict');await p.selectOption('#account','portfolio');assert.match(await p.locator('#status').innerText(),/冻结/);
 assert.deepEqual(errors,[]);console.log('Offline report: 21 accounts, both modes, raw/adjusted ledger, dated rolls and mobile width OK');
 }finally{await b.close()}})().catch(e=>{console.error(e);process.exitCode=1});
