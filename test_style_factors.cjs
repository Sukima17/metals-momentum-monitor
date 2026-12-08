const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const context = {window:{marketStyleObservations:{rows:{}}},location:{search:''},URLSearchParams};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'dist/style-factors.js'),'utf8'),context);
const {compare} = context.window.StyleFactors;
const prior='2026-12-03';
const row=(rank,value,votes,spread=10)=>({rank,value,votes,spread,prior});
const diff=(old,current,dir=1)=>compare(current,old,prior,dir);

test('adds and exits stay distinct from replacement, including exact boundaries',()=>{
  assert.equal(diff(row(80,25,1),row(75,20,4)).event,'新增 Momentum');
  assert.equal(diff(row(75,20,4),row(74,20,4)).event,'退出 Carry');
  assert.equal(diff(row(75,20,2),row(70,20,4)).event,'切换 Carry → Momentum，保留 Value');
  assert.equal(diff(row(80,-22,-5,-10),row(70,-22,-5,-10),-1).event,'退出 Carry');
});
test('gaps suppress switches and incomplete axes allow only verified crossings',()=>{
  assert.equal(diff(row(80,0,0),{...row(0,25,5),prior:'2026-12-02'}).event,'');
  const partial=diff(row(80,null,0),row(70,null,4));
  assert.equal(partial.complete,false);
  assert.equal(partial.event,'退出 Carry，新增 Momentum');
  assert.equal(diff(row(null,0,0),row(90,0,0)).event,'');
});
test('tail thresholds are independent of futures side and style membership',()=>{
  for (const dir of [1,-1]){
    const result=diff({...row(0,0,0),up:[1.19],down:[1.2]},
                      {...row(0,0,0),up:[1.2],down:[1.19]},dir);
    assert.equal(result.event,'');
    assert.equal(result.tails.length,2);
    assert.match(result.tails[0],/上行尾部升至增强线.*1\.19 倍 → 1\.2 倍/);
    assert.match(result.tails[1],/下行尾部回落到增强线.*1\.2 倍 → 1\.19 倍/);
  }
  const cross=context.window.StyleFactors.tailCrossing;
  for(const pair of [[1.4,1.2],[1.19,1],[0,0],[null,1.3],[1.3,null]])assert.equal(cross(...pair),'');
});
