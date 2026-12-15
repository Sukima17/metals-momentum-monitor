// Test the visible account switch, not internal rendering helpers. Never click Scan.
const assert=require('node:assert/strict');
async function checkTabs(p,ledger,manifest){
  const keys=['allocation','overview_method_v1','overview_four_v1'];
  let sections,columns;
  for(const k of keys){
    await p.locator('[data-paper-tab="'+k+'"]').click();
    const panel=p.locator('#allocationPaperPanel');
    await p.waitForFunction(key=>document.querySelector('#allocationPaperPanel')?.dataset.account===key,k,{timeout:7000});
    assert(await panel.isVisible());
    const heads=await panel.locator('h3,h4').allTextContents(),cols=await panel.locator('#arWeights').locator('xpath=../thead').innerText();
    if(!sections){sections=heads;columns=cols;}else{assert.deepEqual(heads,sections);assert.equal(cols,columns);}
    const b=k===keys[0]?ledger:ledger.selective_challengers?.[k],verified=!!b||manifest.status==='awaiting_common_close';
    if(!verified)continue;
    const trs=panel.locator('#arWeights tr');assert.equal(await trs.count(),ledger.scope.length);
    assert.equal(await trs.locator('details').count(),0);
    const mark=manifest.accounts[k==='allocation'?'original':k];
    for(const s of ledger.scope){
      const row=trs.locator('xpath=self::tr[@data-symbol="'+s.symbol+'"]'),cells=row.locator('td');
      const entry=manifest.registration?.accounts?.[k]?.[s.symbol];
      const held=entry?.price?entry.target_lots:mark.positions.find(x=>x.symbol===s.symbol)?.lots||0;
      assert.match((await cells.nth(0).innerText()).replace(/\s/g,''),new RegExp(held?(held>0?'多':'空')+Math.abs(held)+'手':'空仓'));
      if(entry)assert.match(await cells.nth(2).innerText(),held?/事后补录/:/待核日盘/);
      assert.match(await cells.nth(2).innerText(),/预算|每手保证金/);
      if(!mark.plans.some(x=>x.symbol===s.symbol))assert.match(await cells.nth(1).innerText(),/未冻结|待核/);
    }
    if(!b){
      assert.match(await panel.innerText(),/未共同起算/);
      assert.equal(await panel.locator('#allocationEquitySpark svg').count(),0);
    }
  }
  await p.locator('[data-paper-tab="allocation"]').click();
}
module.exports={checkTabs};
