/* Read-only trade overlay. The event stream and active risk lines are independent. */
const FillMarkers=(()=>{
  const strategy="allocation_portfolio_v1",mode="forward_allocation_paper";
  const kinds={
    open:{name:"开仓",glyph:"开",color:"#235e97",shape:"triangle"},
    add:{name:"加仓",glyph:"加",color:"#02796c",shape:"circle"},
    reduce:{name:"减仓",glyph:"减",color:"#a56112",shape:"diamond"},
    close:{name:"平仓",glyph:"平",color:"#974450",shape:"square"},
    reverse:{name:"反手",glyph:"换",color:"#36536a",shape:"diamond"}
  };
  const side=n=>n>0?"多":n<0?"空":"无";
  const lots=n=>n===0?"空仓":side(n)+Math.abs(n)+" 手";
  function day(s){
    if(typeof s!=="string"||!/^\d{4}-\d\d-\d\d$/.test(s))return null;
    const d=new Date(s+"T00:00:00Z");return Number.isFinite(d.valueOf())&&d.toISOString().slice(0,10)===s?s:null;
  }
  function parse(r,index){
    const from=r.from_lots,to=r.to_lots;
    const validLots=Number.isSafeInteger(from)&&Number.isSafeInteger(to);
    if(validLots&&from===to)return null;
    const kind=!validLots?null:!from?"open":!to?"close":from*to<0?"reverse":Math.abs(to)>Math.abs(from)?"add":"reduce";
    const qty=validLots?Math.abs(to-from):null;
    const leg=!kind?"手数未记全":kind==="reverse"?"平"+side(from)+" "+Math.abs(from)+" 手，再开"+side(to)+" "+Math.abs(to)+" 手":
      ({open:"开",add:"加",reduce:"减",close:"平"})[kind]+side(kind==="reduce"||kind==="close"?from:to)+" "+qty+" 手";
    const date=day(r.execution_date),price=Number.isFinite(r.price)&&r.price>0?r.price:null;
    const caveat=!date?"未记录成交交易日":!validLots?"成交手数待核":price===null?"未记录有效成交价":r.fill_basis==="mark_fallback"?"缺开盘价，使用估值记账":"";
    const reason=r.allocation_reason||null;
    return {id:index,from,to,qty,kind,leg,date,price,caveat,reason,signal:day(r.signal_date),
      stopped:!!r.stop_exit_trigger||r.reason==="hard_stop_exit",basis:r.fill_basis||null,booked:r.time||null};
  }
  function archiveRows(book,archive,asset){
    if(!book||!archive||book.mode!==mode||archive.mode!==mode||!book.started_at||
      archive.started_at!==book.started_at||!book.updated_at||archive.updated_at!==book.updated_at||!Array.isArray(archive.position_changes))
      throw Error("历史归档与当前择优组合不是同一快照，未混用数据。");
    return archive.position_changes.flatMap((r,i)=>{
      if(r.strategy_key!==strategy||r.symbol!==asset.symbol||(r.asset_id&&r.asset_id!==asset.id))return [];
      const row=parse(r,i);return row?[row]:[];
    }).sort((a,b)=>String(a.date||"").localeCompare(String(b.date||""))||String(a.booked||"").localeCompare(String(b.booked||""))||b.id-a.id);
  }
  function windowRows(rows,bars){
    const dates=new Set(bars.map(b=>b.date));
    return rows.filter(r=>!r.caveat&&dates.has(r.date));
  }
  function pins(rows,bars){
    const index=new Map(bars.map((b,i)=>[b.date,i])),groups=new Map();
    for(const r of windowRows(rows,bars)){
      const key=r.date+":"+r.price;
      if(!groups.has(key))groups.set(key,{i:index.get(r.date),date:r.date,price:r.price,rows:[]});
      groups.get(key).rows.push(r);
    }
    return [...groups.values()];
  }
  return {kinds,lots,parse,archiveRows,windowRows,pins};
})();
if(typeof module!=="undefined")module.exports=FillMarkers;
