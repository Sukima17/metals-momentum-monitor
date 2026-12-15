/* No scan button or order endpoint: public, read-only smoke on the actual deployment. */
const {chromium}=require('playwright-core'), assert=require('node:assert/strict');
const cfg=require('../config.json'),base=process.env.AUDIT_URL||'https://sukima17.github.io/metals-momentum-monitor/';
(async()=>{
 const browser=await chromium.launch(process.env.BROWSER_BIN?{executablePath:process.env.BROWSER_BIN,headless:true}:{channel:'msedge',headless:true});
 try{
 const ctx=await browser.newContext({timezoneId:'Asia/Shanghai',viewport:{width:1200,height:850}});
 const get=async f=>{const r=await ctx.request.get(base+f+'?accept='+Date.now());assert(r.ok(),f+' '+r.status());return r.json()};
 const r=await get('site-audit.json'),m=await get('latest.json');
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
    const ov=await get('overview-close.json');
    assert.equal(ov.snapshot,m.generated_at,'研究与行情批次不同');
    const dated=m.assets.filter(a=>ov.rows[a.id]?.action&&ov.rows[a.id].date===a.daily_date).map(a=>[a.id,a.daily_date]);
    await p.waitForFunction(pairs=>pairs.every(([id,date])=>{
      const row=document.querySelector('#operationRows [data-asset="'+id+'"]');
      return row?.querySelector('.rd-verdict')&&row.querySelector('.rd-date')?.textContent.includes(date)
        &&row.dataset.freshness===(DecisionDates.expected()===date?'current':'previous');
    }),dated);
    if(path.includes('mobile')){const [h,v]=await Promise.all([get('paper-history.json'),get('selective-forward.json')]);await require('./site_book_tabs.cjs').checkTabs(p,h,v);}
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
