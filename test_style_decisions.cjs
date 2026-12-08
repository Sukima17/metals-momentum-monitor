const assert = require('node:assert/strict');
const test = require('node:test');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');

const prior = '2026-12-04';
const day = '2026-12-07';
const context = {window: {marketStyleObservations: {rows: {}}}, location: {search: '?styleSide=-1'}, URLSearchParams};
for (const file of ['style-factors','style-decisions']) {
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, 'dist', file + '.js'), 'utf8'), context);
}
const D = context.window.StyleDecision;
const row = (spread, rank, value, votes) => ({id: 'copper', prior, spread, rank, value, votes});

test('current fixed style is independent of a previous close and distinguishes neutral from missing', () => {
  assert.equal(D.phase([75,-20,-4]), 'Carry 利多 · Value 偏贵 · Momentum 向下');
  assert.equal(D.phase([70,-18,3]), '三项中性');
  assert.equal(D.phase([null,21,0]), 'Value 偏低（部分可判）');
  assert.equal(D.phase([null,0,0]), '已知项中性（部分可判）');
  assert.equal(D.phase([null,null,null]), '三项待核');
});

test('fixed negative and positive thresholds change independently of a legacy short-side link', () => {
  const old = row(12, 75, -19, -4);
  const current = row(-11, 75, -20, -4);
  const result = D.compare(current, old, prior);
  assert.equal(D.phase(result.v), 'Carry 利空 · Value 偏贵 · Momentum 向下');
  assert.equal(result.event, '切换 Carry 利多 → Carry 利空、Value 偏贵');
  assert.match(result.evidence[0], /跨过 -75、\+75/);
  assert.equal(D.compare({...current, prior:'2026-12-03'}, old, prior).event, '');
  const partial = D.compare({...current, value:null}, old, prior);
  assert.equal(partial.complete, false);
  assert.equal(partial.event, '退出 Carry 利多，新增 Carry 利空');
});

test('only a matching archived date, instrument and settlement close produce a direction and entry gate', () => {
  const record = {side:-1, ready:false, close:90000};
  context.window.styleModelCloses = {[day]: {copper:record}};
  assert.equal(D.model(day, {id:'copper',close:90000}), record);
  for (const [d,r] of [[prior,{id:'copper',close:90000}],[day,{id:'aluminium',close:90000}],[day,{id:'copper',close:89990}]]) {
    const m = D.model(d,r);
    assert.equal(D.direction(m), '待核');
    assert.equal(D.gate(m), '待核');
  }
  assert.equal(D.direction(record),'偏空');
  assert.equal(D.gate(record),'未满足');
  assert.equal(D.direction({side:0}),'观望');
});

test('opposing evidence uses per-factor thresholds, discloses missing or weak readings and explains a wait', () => {
  const long = {side:1}, short = {side:-1};
  assert.equal(D.counter(short,[90,32,-8]), 'Value 偏低 +32');
  assert.equal(D.counter(long,[-70,-2,4]), 'Carry 利空 -70（未达门槛）');
  assert.equal(D.counter(short,[-85,null,-8]), '可用风格中无反向读数（部分可比）');
  assert.equal(D.counter({side:0,blocks:['强度不足','方法与技术相反']},[91,-30,-8]),'方法与技术相反');
});

test('confirmed model turns and style changes both rank ahead of unchanged entry-ready markets', () => {
  const ranked = [
    {name:'ready', model:{ready:true}}, {name:'tailOnly',tails:['下行增强']},
    {name:'switch',event:'退出 Carry 利多'}, {name:'turn',modelTurn:true},
    {name:'both',modelTurn:true,event:'新增 Momentum 向下'}
  ].sort((a,b)=>D.changePriority(b)-D.changePriority(a));
  assert.deepEqual(ranked.map(r=>r.name),['both','turn','switch','ready','tailOnly']);
});
