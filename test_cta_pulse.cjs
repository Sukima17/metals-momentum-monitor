'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),vm=require('node:vm');
const path=require('node:path');
const site=path.resolve(process.argv[2]||'dist');
const obj={window:{}};
vm.runInNewContext(fs.readFileSync(path.join(site,'cta-insights-data.js'),'utf8'),obj);
const {CTA_SNAPSHOT:snap,CTA_RESEARCH:research}=obj.window;
const calc=vm.runInNewContext(fs.readFileSync(path.join(site,'cta-pulse-calc.js'),'utf8')+'\nPulseCalc',obj);
const observe=(v,idx,prior)=>({date:String(idx),close:100,prior:String(prior??idx-1),research:{h:[v,v,v],raw:v,p:v}});
const build=(vals,missing=-1)=>calc.series({history:vals.map((x,i)=>observe(x,i,i===missing?10000:i-1))},'9',x=>x.research,10);
assert.equal(build([20,20,20,-25]).latest.event,'First break');
assert.equal(build([20,20,20,-25,-25]).latest.event,'Trend flip');
assert.equal(build([20,20,20,-25,-25],4).latest.event,'');
assert.equal(build([20,20,20,-25,-25],4).latest.age,1);
assert.equal(build([10,9,-10]).latest.d,-1);
assert.equal(build([99,90,-90]).latest.extremeAge,1);
assert.equal(build([99,90,90]).latest.extremeAge,3);
const assets=snap.assets;
for(const a of assets){
  for(const r of a.history)r.research=research.assets[a.symbol].rows[r.date];
}
const day=assets.map(a=>a.history.at(-1).date).sort().at(-1);
const make=(date,b=10)=>assets.map(a=>calc.series(a,date,r=>r.research,b));
let obs=0,flips=0;
for(const band of [5,10,15]){
  const ms=make(day,band);
  for(const m of ms){
    for(const [i,x] of m.rows.entries()){
      if(x.missing)continue;
      obs++;
      assert.ok(Math.abs(x.raw-x.h.reduce((a,b)=>a+b)/3)<.0011);
      const direction=v=>v>=band?1:v<=-band?-1:0;
      let n=1,k=1;
      for(let j=i-1;j>=0;j--){
        const a=m.rows[j],b=m.rows[j+1];
        if(a.missing||b.r.prior!==a.date||direction(a.raw)!==x.d)break;
        n++;
        if(k===i-j&&a.stage===x.stage)k++;
      }
      assert.equal(x.age,n);
      assert.equal(x.phaseAge,k);
      if(x.event==='Trend flip'){
        assert.equal(x.age,2);
        assert.equal(x.old,-x.d);flips++;
      }
      if(x.event==='Short risk'||x.event==='S + M risk'){
        assert.equal(x.s,-x.old);assert.equal(x.prev.s,-x.old);
      }
    }
  }
  for(const date of ['2026-01-02','2026-04-30','2026-06-10','2026-11-06','2026-12-14',day]){
    const sample=make(date,band);
    for(const [i,m] of sample.entries()){
      assert.ok(m.rows.every(x=>x.date<=date));
      const x=m.latest,all=ms[i].rows.findLast(x=>x.date<=date);
      for(const f of ['d','stage','age','event','review','phaseAge','extremeAge','swing','netTurn'])assert.equal(x?.[f],all?.[f]);
    }
    for(const p of calc.pairs(sample).filter(p=>!p.missing)){
      assert.equal(p.x.date,p.y.date);assert.ok(p.x.date<=date);
      assert.equal(p.delta,p.x.raw-p.y.raw);
    }
    for(const b of calc.breadth(sample.filter(m=>m.a.symbol!=='HRC'),band)){
      assert.equal(b.bull+b.bear+b.flat,b.n);
      assert.ok(b.date<=date);
      assert.ok(b.votes.every(v=>v.g.every(c=>c.date===b.date)));
      assert.equal(b.votes.filter(v=>v.name==='Copper').length,1);
      assert.equal(b.b,(b.bull-b.bear)*100/b.n);
    }
  }
}
console.log('Verified',obs,'close/band cases,',flips,'trend flip events, 18 history slices and synthetic boundary cases.');
