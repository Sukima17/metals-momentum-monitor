const assert=require("node:assert/strict"),F=require("./dist/fill-markers.js"),T=require("./dist/trade-levels.js");
const a={symbol:"ZN0",id:"zinc"},book={mode:"forward_allocation_paper",started_at:"s",updated_at:"t",scope:[a],positions:[{asset_id:"zinc",signed_lots:0}]};
const source={asset_id:"zinc",symbol:"ZN0",strategy_key:"allocation_portfolio_v1",execution_date:"2026-12-03",time:"2026-12-04T00:30:00+08:00",signal_date:"2026-12-02",price:24300,allocation_reason:"原账本原因"};
const pairs=[[0,-4,"open",4],[-4,-7,"add",3],[-7,-3,"reduce",4],[-3,0,"close",3],[2,-3,"reverse",5]];
const raw=pairs.map(([from_lots,to_lots])=>({...source,from_lots,to_lots}));
raw.push({...raw[0],execution_date:undefined},{...raw[0],fill_basis:"mark_fallback"},{...raw[0],price:null},{...raw[0],to_lots:0},{...raw[0],strategy_key:"forced"},{...raw[0],asset_id:"copper"});
const archive={...book,position_changes:raw};
const rows=F.archiveRows(book,archive,a);
assert.equal(rows.length,8);assert.equal(F.parse(raw[0],0).date,"2026-12-03");
for(let i=0;i<5;i++){const r=F.parse(raw[i],i);assert.equal(r.kind,pairs[i][2]);assert.equal(r.qty,pairs[i][3])}
const bars=[{date:"2026-12-03"}],pins=F.pins(rows,bars);assert.equal(pins.length,1);assert.equal(pins[0].rows.length,5);assert.equal(pins[0].price,24300);assert.equal(F.windowRows(rows,[{date:"2026-12-04"}]).length,0);
assert.equal(T.plan(a,{paper_trading:book}).primary,null);assert.throws(()=>F.archiveRows(book,{...archive,updated_at:"wrong"},a));assert.throws(()=>F.archiveRows(book,{...archive,started_at:"other"},a));
console.log("Trade types, opposite sides, multi-fill collision, flat/no lines, archival integrity, no inferred dates OK");
