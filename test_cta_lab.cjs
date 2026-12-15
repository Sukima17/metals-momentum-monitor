const test=require("node:test"),assert=require("node:assert/strict");
const {project}=require("./dist/cta-paths.js");
const {quadrant}=require("./dist/cta-map.js");
const {stats,startOf}=require("./dist/style-interest.js");
global.window={};
require("./dist/cta-insights-data.js");
require("./dist/style-interest-data.js");
const {CTA_SNAPSHOT:snap,CTA_RESEARCH:research,styleOpenInterest:oi}=window;
const day="2026-12-15";
const asset=sym=>snap.assets.find(a=>a.symbol===sym);
for(const a of snap.assets)for(const row of a.history)row.research=research.assets[a.symbol].rows[row.date];
function run(a,r,mode,n=5,shape="gradual"){
  return project(a,r,research.assets[a.symbol],research.audit,mode,n,shape);
}
test("visible dates rebuild the published state, including inception and the pre-report period",()=>{
  let checked=0;
  for(const a of snap.assets){
    const rows=a.history.filter(r=>r.research);
    for(const r of rows){
      const curves=run(a,r,"primary");
      assert.equal(curves?.length,5,a.symbol+" "+r.date);
      assert.ok(curves.every(c=>c.every(p=>Number.isFinite(p.p)&&Math.abs(p.p)<=100&&p.close>0)));
      assert.ok(curves[2].every(p=>p.close===r.close));
      checked++;
    }
    for(const m of ["raw","weekly"]){
      const r=rows.at(-1);
      assert.ok(run(a,r,m,10,"first"));
      const late=run(a,r,m,10,"last");
      assert.deepEqual(late[0].slice(0,9),late[2].slice(0,9));
    }
  }
  assert.ok(checked>0);
});
test("as-of path is insensitive to later prices and starts at the unclipped offset",()=>{
  const a=asset("PB0"), r=a.history.find(o=>o.date===day);
  if(!r)return;
  const z=run(a,r,"primary");
  assert.equal(r.research.p,-100);
  assert.ok(Math.abs(z[1][4].p+79.162)<.001);
  assert.deepEqual(run({...a,history:[...a.history.filter(v=>v.date<=day),{date:"2027-01-01",close:3}]},r,"primary"),z);
  assert.ok(Math.abs(run(asset("NI0"),asset("NI0").history.find(o=>o.date===day),"primary")[1][4].p+88.734)<.001);
});
test("the axes are long and short, median horizon does not redefine a quadrant",()=>{
  assert.deepEqual([[4,-1,1],[-1,4,-5],[.1,-9,-9],[-3,3,1],[0,5,6],[3,-3,0]].map(quadrant),[0,1,2,3,4,4]);
});
test("trailing OI ignores future values, uses inclusive empirical rank and no gap fill",()=>{
  const d=["2026-12-10","2026-12-11","2026-12-14",day];
  const rows=[[d[0],20],[d[2],20],[day,9999]];
  const s=stats(rows,d[2],12,d);
  assert.equal(s.pct,100);assert.equal(s.one,null);assert.equal(s.z,null);assert.equal(s.n,2);
  assert.equal(stats(rows,d[1],12,d),null);
  assert.equal(startOf("2024-02-29",12),"2023-02-28");
});
test("reported base metal samples match the 243-day evidence",()=>{
  for(const [symbol,count,change,pct] of [["CU0",654602,4394,91.4],["AL0",888558,-10606,99.6],["ZN0",225572,-4355,70.4],["PB0",138383,-2254,81.1]]){
    const rows=oi.assets[symbol].rows;
    if(!rows.some(([d])=>d===day))continue;
    const s=stats(rows,day,12,rows.map(r=>r[0]));
    assert.deepEqual([s.n,s.current,s.one,+s.pct.toFixed(1)],[243,count,change,pct]);
    assert.equal(s.bins.reduce((n,b)=>n+b.days.length,0),s.n);
  }
});
