/* Read-only smoke and data parity on a local Pages artifact or the deployed URL. */
const fs=require('node:fs'),path=require('node:path'),http=require('node:http'),assert=require('node:assert/strict');
const {chromium}=require('playwright');
(async()=>{
  const arg=process.argv[2];let server,base;
  if(/^https:\/\//.test(arg))base=arg;else{
    const root=path.resolve(arg);
    server=http.createServer((req,res)=>{let file=path.join(root,decodeURIComponent(new URL(req.url,'http://local').pathname));
      if(!file.startsWith(root+path.sep)&&file!==root){res.writeHead(404).end();return}
      if(file===root||file.endsWith(path.sep))file=path.join(root,'index.html');
      if(!fs.existsSync(file)){res.writeHead(404).end();return}
      res.setHeader('Content-Type',({'.js':'application/javascript','.css':'text/css','.html':'text/html; charset=utf-8','.json':'application/json'})[path.extname(file)]||'application/octet-stream');
      fs.createReadStream(file).pipe(res);});
    await new Promise(f=>server.listen(0,'127.0.0.1',f));base='http://127.0.0.1:'+server.address().port+'/';
  }
  const browser=await chromium.launch({channel:'msedge',headless:true});
  try{
    for(const width of [1440,390]){
      const pg=await browser.newPage({viewport:{width,height:850},isMobile:width===390});const errors=[];
      pg.on('pageerror',e=>errors.push(e.message));
      await pg.goto(base+'?release=four-votes-'+Date.now()+'#operation');
      await pg.waitForFunction(()=>[...document.querySelectorAll('.rd-fixed b')].some(x=>x.textContent.includes(' 中')),{},{timeout:45000});
      const data=await pg.evaluate(async()=>{const j=await (await fetch('latest.json?t='+Date.now())).json(),s=await(await fetch('overview-close.json?t='+Date.now())).json();return {j,s}});
      const {j,s}=data;assert.equal(s.snapshot,j.generated_at);
      const n=j.assets.length;assert.equal(await pg.locator('.rd-row').count(),n);
      const headlines=()=>pg.locator('.rd-verdict').allTextContents();const expected=j.assets.map(a=>s.rows[a.id].action||'待核');assert.deepEqual(await headlines(),expected);
      assert.equal(await pg.locator('[data-operation-view=A]').getAttribute('aria-pressed'),'true');
      assert.equal(await pg.locator('.rd-comp').count(),0);
      async function checkVotes(source){
        for(const a of j.assets){
          const r=s.rows[a.id], entry=r[source],vs=entry?.votes,row=pg.locator('.rd-row[data-asset="'+a.id+'"]'),btn=row.locator('.rd-cons-toggle');
          const count=n=>vs.filter(v=>v===n).length;
          assert.equal(await btn.locator('b').textContent(),vs?count(1)+' 多 · '+count(-1)+' 空 · '+count(0)+' 中':'待核');
          assert.equal(await btn.locator('.rd-major').textContent(),!vs?'无同日四票':count(1)>=3?'多数偏多':count(-1)>=3?'多数偏空':'未形成多数');
          const f=r.official?.votes, votes=f?Object.values(f):[],inside=j.paper_trading.scope.some(x=>x.id===a.id);
          assert.equal(await row.locator('.rd-cell b').nth(1).textContent(),!inside?'池外':!f?'待核':votes.filter(n=>n===1).length>=2?'偏多':votes.filter(n=>n===-1).length>=2?'偏空':'未形成方向');
        }
      }
      await checkVotes('main');
      const one=pg.locator('.rd-row').first();
      await one.locator('.rd-cons-toggle').click();
      assert.deepEqual(await one.locator('.rd-ballot-list b').allTextContents(),s.rows[j.assets[0].id].main.votes.map(n=>n===1?'多':n===-1?'空':'中'));
      await one.locator('.rd-more > summary').click();
      assert(await one.locator('.oldbox').isVisible());
      await pg.locator('#rdLane').selectOption('month');assert.deepEqual(await headlines(),expected);
      await checkVotes('month');
      await pg.locator('[data-operation-view=C]').click();assert.equal(await pg.locator('.rd-comp').count(),n);
      assert.deepEqual(await headlines(),expected);
      assert(await one.locator('.rd-ballots').isVisible());
      const first=j.assets[0],p=j.paper_trading.positions.find(t=>t.asset_id===first.id);
      if(p&&Number.isInteger(p.signed_lots))assert((await pg.locator('.rd-comp').first().innerText()).includes(Math.abs(p.signed_lots)+' 手'));
      await pg.locator('#rdAsset').selectOption(first.id);assert.equal(await pg.locator('.rd-row').count(),1);
      const link=await pg.locator('.rd-head a').getAttribute('href');
      async function check(id,n){
        const wrap=pg.locator('#'+id),btn=pg.locator('[data-expand="'+id+'"]');
        assert.equal(await wrap.locator('tbody tr').count(),n);
        await wrap.scrollIntoViewIfNeeded();
        const r=await wrap.evaluate(e=>{const th=e.querySelector('th'),top=th.getBoundingClientRect().top;
          e.scrollTop=e.scrollHeight;e.scrollLeft=e.scrollWidth;
          return [e.scrollTop,Math.abs(top-th.getBoundingClientRect().top),e.scrollLeft,e.scrollWidth,e.clientWidth]});
        if(n>15){assert(r[0]>0,id+' has no vertical scroll');assert(r[1]<4,id+' header moved '+r[1])}
        if(width===390&&r[3]>r[4])assert(r[2]>0);
        await btn.click();assert.equal(await btn.getAttribute('aria-expanded'),'true');await btn.click();
      }
      await check('trendScroll',j.trend_ranking.rows.length);
      const acs=j.paper_trading.individual_forced.accounts;
      await check('homeSoloScroll',acs.find(x=>x.asset_id===first.id).history.length);
      await pg.locator('#rdAccount').selectOption(j.assets[1].id);await check('homeSoloScroll',acs.find(x=>x.asset_id===j.assets[1].id).history.length);
      await pg.locator('[data-paper-tab=allocation]').click();await check('equityScroll',j.paper_trading.daily_history.length);
      await pg.goto(new URL(link,base).href);const acct=j.paper_trading.individual_forced.accounts.find(x=>x.asset_id===first.id);
      await pg.waitForSelector('#assetPaperHistoryRows tr');await check('soloScroll',acct.history.length);
      assert.deepEqual(errors,[]);console.log(width+'px OK',j.generated_at,n+' conclusions, scroll rows',j.trend_ranking.rows.length,j.paper_trading.daily_history.length,acct.history.length);
      await pg.close();
    }
  }finally{await browser.close();server?.close()}
})().catch(e=>{console.error(e);process.exit(1)});
