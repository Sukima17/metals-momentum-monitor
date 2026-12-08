// Same check against the local build + pinned published fixture, or the deployed site.
const {chromium}=require('playwright'),fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({channel:'msedge',headless:true});
 try{
  const live=process.env.PUBLIC_PAPER_TEST==='1',base=live?'https://sukima17.github.io/metals-momentum-monitor/':'http://paper.test/';
  const page=await browser.newPage({viewport:{width:390,height:844}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
  if(!live)await page.route('http://paper.test/**',async r=>{
   const name=path.basename(new URL(r.request().url()).pathname)||'index.html';
   let file=path.join(__dirname,process.env.PAPER_FIXTURE||'state/repair-paper-ui',name);
   if(!fs.existsSync(file))file=path.join(__dirname,'dist',name);
   return fs.existsSync(file)?r.fulfill({path:file}):r.fulfill({status:404});
  });
  await page.goto(base+'?check=paper-format#paper',{waitUntil:'domcontentloaded'});
  await page.waitForFunction(()=>typeof state!=='undefined'&&state.data?.paper_trading?.phase==='delivery_month');
  assert(await page.locator('.paper-tabs').isVisible(),'旧版两个模拟盘页签不可见');
  assert(await page.locator('#individualPaperPanel').isVisible(),'逐品种默认面板不可见');
  await page.locator('[data-paper-tab="allocation"]').click();
  assert(await page.locator('#allocationReview').isVisible(),'原版组合复盘不可见');
  await page.waitForFunction(()=>document.querySelector('#arArchiveStatus')?.textContent.includes('完整留存账本'));
  const data=await page.evaluate(()=>{const p=state.data.paper_trading;return {seed:p.initial_cash,days:p.daily_history.length,
   count:p.history_count,ind:p.individual_forced.accounts.map(r=>r.history.length),equity:p.strategies[0].equity,
   cash:p.strategies[0].return_pct,negative:p.daily_history.some(r=>r.daily_pnl<0)}});
  assert.equal(data.seed,10000000);assert(data.days>=63 && data.count>=381 && data.negative);
  assert(data.ind.every(v=>v>1));assert(Math.abs(data.cash-(data.equity/data.seed-1)*100)<1e-7);
  assert(await page.locator('#allocationEquitySpark svg').isVisible(),'原组合权益曲线不可见');
  assert(await page.locator('#arChart').isVisible());assert.equal(await page.locator('#arWeights tr').count(),13);
  await page.setViewportSize({width:1440,height:950});
  await page.locator('[data-paper-tab="individual"]').click();assert.equal(await page.locator('#individualPaperRows tr').count(),20);
  await page.goto(base+'asset.html?id=copper',{waitUntil:'domcontentloaded'});
  await page.waitForSelector('#assetPaperSpark svg');assert(await page.locator('#assetPaperHistoryRows tr').count()>1);
  assert.equal(errors.length,0,errors.join('; '));console.log('双页签、20独立盘、13个候选位、组合与沪铜累计曲线均通过',base,JSON.stringify(data));
 }finally{await browser.close()}
})().catch(e=>{console.error(e.message);process.exitCode=1});
