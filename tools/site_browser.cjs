/* No scan button or order endpoint: public, read-only smoke on the actual deployment. */
const {chromium}=require('playwright-core'), assert=require('node:assert/strict');
const cfg=require('../config.json'),base=process.env.AUDIT_URL||'https://sukima17.github.io/metals-momentum-monitor/';
(async()=>{
 const browser=await chromium.launch(process.env.BROWSER_BIN?{executablePath:process.env.BROWSER_BIN,headless:true}:{channel:'msedge',headless:true});
 try{
 const ctx=await browser.newContext({timezoneId:'Asia/Shanghai',viewport:{width:1200,height:850}});
 const crypto=require('node:crypto');
 async function get(f,digest){
  for(let i=0;i<5;i++){
   const r=await ctx.request.get(base+f+'?accept='+Date.now()+'-'+i,{headers:{'Cache-Control':'no-cache'}});
   if(r.ok()){
    const bytes=await r.body();
    if(digest?crypto.createHash('sha256').update(bytes).digest('hex')===digest:
        !process.env.GITHUB_RUN_ID||JSON.parse(bytes).release===process.env.GITHUB_RUN_ID)return JSON.parse(bytes);
   }
   if(i<4)await new Promise(resolve=>setTimeout(resolve,2500));
  }
  throw Error(f+' 未收到本次已核验的发布批次');
 }
 const r=await get('site-audit.json');
 function checked(f){assert(r.files[f],f+' 不在发布清单中');return get(f,r.files[f])}
 const [m,ov]=await Promise.all(['latest.json','overview-close.json'].map(checked));
 assert.equal(ov.snapshot,m.generated_at,'研究与行情批次不同');
 const jobs=Object.keys(r.pages).filter(s=>s!=='asset.html').map(s=>[s,null]);
 for(const a of cfg.assets)jobs.push(['asset.html?id='+encodeURIComponent(a.id),a]);
 jobs.push(['index.html?mobile=1',null]);
 const completed=[],fail=[];
 async function worker(){for(;;){
  const job=jobs.shift();if(!job)return;
  const [path,a]=job,p=await ctx.newPage(),errors=[];p.setDefaultTimeout(30000);
  p.on('pageerror',e=>errors.push(String(e)));p.on('response',x=>{if(x.url().startsWith(base)&&x.status()>=400)errors.push(x.status()+' '+x.url().split('?')[0])});
  try{
   if(path.includes('mobile'))await p.setViewportSize({width:390,height:844});
   await p.goto(base+path,{waitUntil:'load'});assert((await p.title()).trim(),path);
   if(a){await p.waitForFunction(s=>document.querySelector('#assetTitle')?.innerText.includes(s),a.name);
    const actual=m.assets.find(b=>b.id===a.id);
    if(actual?.status!=='missing')await p.waitForFunction(s=>document.querySelector('#assetAsOf')?.innerText.includes(s),actual.daily_date);
   }else if(path.startsWith('index.html')){
    await p.waitForFunction(n=>document.querySelectorAll('#operationRows [data-asset]').length>=n&&document.querySelector('#opportunityCards')?.children.length>=n,cfg.assets.length);
    if(r.pages['portfolio-risk.html'])assert(await p.locator('a[href="portfolio-risk.html"]').count()>=1,'组合风险入口缺失');
    const dated=m.assets.filter(a=>ov.rows[a.id]?.action&&ov.rows[a.id].date===a.daily_date).map(a=>[a.id,a.daily_date]);
    await p.waitForFunction(pairs=>pairs.every(([id,date])=>{
      const row=document.querySelector('#operationRows [data-asset="'+id+'"]');
      const day=DecisionDates.expected(),kind=row?.dataset.freshness,label=row?.querySelector('.rd-date')?.textContent;
      if(!row?.querySelector('.rd-verdict')||!label)return false;
      if(day&&date<day&&['individual','provisional'].includes(kind)){
        return label.includes(day)&&label.includes(kind==='individual'?'单品种确认':'收盘初判')
          &&!row.querySelector('.rd-cells')?.textContent.includes('同日正式记录');
      }
      return label.includes(date)&&kind===(day===date?'current':'previous');
    }),dated);
    if(path.includes('mobile')){const [h,v]=await Promise.all(['paper-history.json','selective-forward.json'].map(checked));await require('./site_book_tabs.cjs').checkTabs(p,h,v);}
   }else if(path==='portfolio-risk.html'){
    const risk=r.portfolio_risk;
    if(risk.error)await p.getByText(/组合风险待核/).waitFor();
    else{
     await p.locator('#cards article').nth(2).waitFor();
     assert((await p.locator('#footer').innerText()).includes(risk.stamp.slice(0,19).replace('T',' ')));
     for(const [i,b] of risk.books.entries()){
      const card=p.locator('#cards article').nth(i);
      assert((await card.innerText()).includes(b.asof));
      await p.locator('#books button').nth(i).click();
      assert.equal(await p.locator('#breakdown tbody tr').count(),b.pos.length);
     }
    }
   }else if(path==='data-health.html'){
    await p.waitForFunction(n=>document.querySelectorAll('#rows tr').length===n,Object.keys(r.modules).length);
   }else{
    await p.waitForFunction(()=>document.body.innerText.trim().length>50);
   }
   assert.deepEqual(errors,[],path);completed.push(path);
  }catch(e){fail.push(path+': '+e.message.slice(0,400)+' '+errors.join(';'))}
  finally{await p.close()}
 }}
 await Promise.all([worker(),worker(),worker()]);console.log('实际网页通过 '+completed.length+' 项',completed.join('、'));
 if(fail.length)throw Error(fail.join('\n'));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
