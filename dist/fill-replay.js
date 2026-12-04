/* Rendering adapter: date/price coordinates are supplied by the candle chart. */
function createFillReplay(data,asset,redraw){
  const $=id=>document.getElementById(id),select=$("fillSelect"),visibility=$("fillVisible"),e=escapeHtml,f=n=>fmt(n,asset.decimals);
  const book=data.paper_trading,meta=FillMarkers.kinds;
  let rows=[],visible=[],groups=[],selected=null,state="loading",err="",pickBar=null;
  const name=r=>r.kind?meta[r.kind].name:"待核",summary=r=>r.date+" · "+r.leg;
  function showDetail(){
    const r=visible.find(r=>r.id===selected),box=$("fillDetail");
    box.hidden=!r;
    if(!r){box.replaceChildren();return}
    box.innerHTML='<div class="fill-main"><b class="fill-kind fk-'+r.kind+'">'+e(r.stopped?"止损平仓":name(r))+'</b><strong>'+e(r.leg)+'</strong><time>'+e(r.date)+' · 成交交易日</time></div>'+
      '<div class="fill-facts"><div><small>账本模拟成交价</small><b>'+f(r.price)+' <small>'+e(asset.unit)+'</small></b></div><div><small>成交前 → 成交后</small><b>'+e(FillMarkers.lots(r.from))+' → '+e(FillMarkers.lots(r.to))+'</b></div></div>'+
      '<p><b>账本原因：</b>'+e(r.reason||"原账本未记录具体原因")+'</p><small class="fill-muted">'+
      e((r.signal?"信号日 "+r.signal+" · ":"")+(r.basis==="daily_open"?"按交易日开盘价模拟成交":"原账本价格，未单列成交口径")+(r.booked?" · 记账 "+r.booked:""))+'</small>';
    select.value=String(r.id);
  }
  function paintSelection(){
    document.querySelectorAll("#chartPlot [data-fill-ids]").forEach(el=>el.classList.toggle("selected",el.dataset.fillIds.split(",").includes(String(selected))));
  }
  function choose(id){
    const r=visible.find(r=>r.id===id);if(!r)return;
    selected=id;showDetail();paintSelection();if(pickBar)pickBar(r.date);
  }
  function panel(){
    visibility.disabled=state!=="ready";select.disabled=!visible.length||!visibility.checked;
    const eligible=rows.filter(r=>!r.caveat),unplaced=rows.filter(r=>r.caveat),other=eligible.length-visible.length;
    const status=$("fillStatus"),archive=$("fillArchive");
    status.textContent=state==="loading"?"正在核对组合成交归档…":state==="error"?err:
      !rows.length?"本品种没有择优组合的模拟成交记录。":
      "本区间 "+visible.length+" 笔可定位 · 区间外或无对应K线 "+other+" 笔 · 待核 "+unplaced.length+" 笔。"+(visibility.checked?" 点图上标记或从右侧选择。":" 成交标记已隐藏。");
    if(state==="error"){const btn=document.createElement("button");btn.textContent="重新读取归档";btn.onclick=load;status.append(" ",btn)}
    select.innerHTML=visible.length?visible.slice().reverse().map(r=>'<option value="'+r.id+'">'+e(summary(r))+'</option>').join(""):'<option>无可定位成交</option>';
    if(!visibility.checked)selected=null;
    else if(!visible.some(r=>r.id===selected))selected=visible.at(-1)?.id??null;
    showDetail();
    const extra=[...eligible.filter(r=>!visible.some(v=>v.id===r.id)),...unplaced];
    archive.hidden=!extra.length;
    $("fillArchiveLabel").textContent="其他账本记录（"+extra.length+" 笔）";
    $("fillArchiveRows").innerHTML=extra.slice().reverse().map(r=>'<p><b>'+e(r.date||"交易日未留存")+' · '+e(r.leg)+'</b>　'+
      (r.price===null?"价格待核":(r.basis==="mark_fallback"?"估值记账价 ":"账本价 ")+f(r.price))+'　'+e(r.caveat||"不在当前K线窗口")+'<br>'+
      e((r.booked?"记账 "+r.booked+"；":"")+(r.reason||"原账本未记录具体原因"))+'</p>').join("");
  }
  function layout(bars){visible=FillMarkers.windowRows(rows,bars);groups=FillMarkers.pins(visible,bars);panel();return visibility.checked?groups:[]}
  function markup(g,x,y){
    const row=g.rows.at(-1),color=meta[row.kind].color,ids=g.rows.map(r=>r.id).join(",");
    const shape=({open:'<path d="M0 -6 L6 5 H-6 Z"/>',add:'<circle r="5"/>',reduce:'<path d="M0 -6 L6 0 0 6 -6 0 Z"/>',close:'<rect x="-4.5" y="-4.5" width="9" height="9" rx="1"/>',reverse:'<path d="M-7 0l4-5 4 5-4 5z M0 0l4-5 4 5-4 5z"/>'})[row.kind];
    return '<g class="fill-pin'+(g.rows.some(r=>r.id===selected)?" selected":"")+'" data-fill-ids="'+ids+'" transform="translate('+x+' '+y+')"><title>'+e(g.date+" · "+g.rows.map(r=>r.leg).join("；")+" @ "+f(g.price))+'</title><circle class="pin-ring" r="8"/><g fill="'+color+'" stroke="#fff" stroke-width="1.2">'+shape+'</g></g>';
  }
  // For dense/mobile views prefer the real mark under the finger; an exact price/day collision cycles its entries.
  function hit(px,py,x,y){
    if(!visibility.checked)return false;
    const near=groups.map(g=>({g,d:Math.hypot(px-x(g.i),py-y(g.price))})).filter(v=>v.d<=14).sort((a,b)=>a.d-b.d)[0];
    if(!near)return false;
    const rr=near.g.rows;choose(rr[(rr.findIndex(r=>r.id===selected)+1)%rr.length].id);return true;
  }
  function onDay(day){
    const rr=visible.filter(r=>r.date===day);if(visibility.checked&&rr.length)choose(rr[(rr.findIndex(r=>r.id===selected)+1)%rr.length].id);
  }
  async function load(){
    state="loading";redraw();
    try{
      const u=new URL(book?.history_url||"paper-history.json",location.href);u.searchParams.set("v",book?.updated_at||"");
      const res=await fetch(u,{cache:"no-store"});if(!res.ok)throw Error("未能读取成交归档");
      rows=FillMarkers.archiveRows(book,await res.json(),asset);state="ready";
    }catch(ex){rows=[];state="error";err="历史成交暂不可用："+ex.message}
    redraw();
  }
  select.onchange=()=>choose(Number(select.value));visibility.onchange=redraw;
  return {layout,markup,hit,onDay,load,connect:cb=>{pickBar=cb;paintSelection();return visible.find(r=>r.id===selected)?.date}};
}
