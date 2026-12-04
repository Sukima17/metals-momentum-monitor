(() => {
  "use strict";
  const $=id=>document.getElementById(id), snapshot=window.CTA_SNAPSHOT;
  if(!snapshot?.assets?.length){$("rows").textContent="暂无已发布的行情快照。";return}
  const {chart,signed}=CtaCharts;
  const assets=snapshot.assets;
  const order=["CU0","CAD","HG","AL0","AHD","NI0","NID","ZN0","ZSD","PB0","PBD","SN0","SND","AO0","LC0","AU0","GC","AG0","SI","PT0","XPT","PD0","XPD","SS0","RB0","HC0","HRC","I0","FEF","J0","JM0","SF0","SM0"];
  const indices=new Map(assets.map(a=>[a.symbol,new Map(a.history.map(r=>[r.date,r]))]));
  const dates=[...new Set(assets.flatMap(a=>a.history.map(r=>r.date)))].sort().reverse();
  $("day").replaceChildren(...dates.map(d=>new Option(d,d)));
  for(const venue of new Set(assets.map(a=>a.exchange))) $("market").add(new Option(venue,venue));
  $("lastBuilt").textContent=snapshot.built.slice(0,16).replace("T"," ");
  const requested=new URLSearchParams(location.search);
  if(dates.includes(requested.get("date"))) $("day").value=requested.get("date");
  let selected=indices.has(requested.get("symbol"))?requested.get("symbol"):"CU0";
  let view="tracker";
  const viewNames={overview:"tracker",signals:"signals",detail:"signals",chartbook:"charts"};
  const intro={
    tracker:"查看各市场收盘后的趋势仓位，以及与 Kpler 报告的差距。",
    signals:"先看短、中、长期是否同向，再看各条规则如何合成仓位。",
    charts:"按同一日期对齐价格、仓位和趋势信号，逐个品种查看。"
  };
  const onDay=a=>indices.get(a.symbol).get($("day").value);
  const filtered=()=>assets.filter(a=>(!$("market").value||a.exchange===$("market").value)&&(!$("sector").value||a.sector===$("sector").value)).sort((a,b)=>order.indexOf(a.symbol)-order.indexOf(b.symbol));
  function cell(value,domain,unit){
    const span=document.createElement("span");span.className="bar-cell";
    const track=document.createElement("span");track.className="mini-bar";
    if(value!=null&&value!==0){const bar=document.createElement("i");bar.style[value>0?"left":"right"]="50%";bar.style.width=Math.min(50,50*Math.abs(value)/domain)+"%";bar.style.background=value>0?"var(--long)":"var(--short)";track.append(bar)}
    const b=document.createElement("b");b.textContent=signed(value,unit);span.append(track,b);return span;
  }
  function charts(universe){
    const draw=a=>chart(a,$("day").value,$("window").value,$("priceMode").value);
    const focus=universe.find(a=>a.symbol===selected);
    if(view==="tracker") $("focus").replaceChildren(...(focus?[draw(focus)]:["当前筛选下没有品种。"]));
    if(view==="charts"){
      $("gallery").replaceChildren(...universe.map(draw));
      $("chartCount").textContent=universe.length?"当前显示 "+universe.length+" 个市场":"当前筛选下没有品种";
    }
    if(view!=="signals")return;
    $("focusSelect").replaceChildren(...universe.map(a=>new Option(a.name+" · "+a.exchange+" · "+a.symbol,a.symbol)));
    if(focus)$("focusSelect").value=focus.symbol;
    CtaSignals.detail(focus,$("day").value,Number($("riskTarget").value),snapshot.rules);
    renderSignals();
  }
  function renderSignals(){
    CtaSignals.table(filtered(),$("day").value,indices,$("signalFilter").value,symbol=>{
      selected=symbol;render();$("detail").scrollIntoView({block:"start"});
    });
  }
  function render(){
    const universe=filtered(),key=$("model").value,delta=key==="tracked"?"trackedChange":"change";
    if(!universe.some(a=>a.symbol===selected)) selected=universe[0]?.symbol;
    const eligible=universe.filter(a=>key==="net"||a.reports.some(r=>r.issue<=$("day").value));
    const observed=eligible.map(onDay).filter(r=>r&&r[key]!=null),comp=observed.filter(r=>r[delta]!=null);
    $("coverage").textContent=observed.length+" / "+eligible.length;$("long").textContent=observed.filter(r=>r[key]>0).length;$("short").textContent=observed.filter(r=>r[key]<0).length;
    $("moved").textContent=comp.filter(r=>r[delta]!==0).length+" / "+comp.length;
    $("matrixNote").textContent=key==="tracked"?"以所选日期当时已发布的最近一期 Kpler 仓位为起点，逐日累加模型变化。":"八条趋势规则等权合成仓位。右栏显示与上一可比交易日的差值，单位为百分点。";
    if(key==="tracked"&&!eligible.length&&universe.length)$("matrixNote").textContent="截至所选日期，这组品种还没有已发布的报告起点。选择 Eight-rule model 可查看价格模型估算。";
    const score=a=>{const r=onDay(a);if($("sort").value==="net")return r?.[key]??-Infinity;if($("sort").value==="change")return Math.abs(r?.[delta]??NaN)|| (r?.[delta]===0?0:-Infinity);return 0};
    const sorted=universe.slice().sort((a,b)=>score(b)-score(a)||order.indexOf(a.symbol)-order.indexOf(b.symbol));
    const table=document.createElement("table");table.className="cta-position-table";table.innerHTML="<thead><tr><th>Instrument</th><th>Net exposure</th><th>1-day change</th></tr></thead><tbody></tbody>";
    const body=table.tBodies[0],domain=Math.max(25,...comp.map(r=>Math.abs(r[delta])));
    for(const a of sorted){
      const r=onDay(a),tr=body.insertRow();if(a.symbol===selected)tr.className="selected";
      const b=document.createElement("button");b.type="button";b.dataset.symbol=a.symbol;b.setAttribute("aria-pressed",String(a.symbol===selected));
      b.innerHTML=a.name+"<small>"+a.exchange+" · "+a.symbol+"</small>";
      b.onclick=()=>{selected=a.symbol;render();if(matchMedia("(max-width:880px)").matches)$("focus").scrollIntoView({block:"start"})};
      tr.insertCell().append(b);tr.insertCell().append(cell(r?.[key],100,"%"));tr.insertCell().append(cell(r?.[delta],domain," pp"));
    }
    $("rows").replaceChildren(table);
    if(!universe.length)$("rows").append("当前筛选下没有品种。");
    charts(universe);
  }
  for(const id of ["day","model","market","sector","sort","window","priceMode"]) $(id).addEventListener("change",render);
  $("signalFilter").onchange=renderSignals;
  $("focusSelect").onchange=()=>{selected=$("focusSelect").value;render()};
  $("riskTarget").onchange=()=>CtaSignals.detail(assets.find(a=>a.symbol===selected),$("day").value,Number($("riskTarget").value),snapshot.rules);
  $("fullDate").onclick=()=>{
    const k=$("model").value,universe=filtered().filter(a=>k==="net"||a.reports.length);
    const complete=dates.find(d=>universe.length&&universe.every(a=>indices.get(a.symbol).get(d)?.[k]!=null));
    if(complete){$("day").value=complete;render()}
  };
  function openView(){
    const section=location.hash.slice(1)||"overview";
    if(section!=="method")view=viewNames[section]||"tracker";
    for(const el of document.querySelectorAll("[data-views]"))el.hidden=!el.dataset.views.split(" ").includes(view);
    for(const link of document.querySelectorAll("[data-tab]")){
      if(link.dataset.tab===view)link.setAttribute("aria-current","page");
      else link.removeAttribute("aria-current");
    }
    $("viewIntro").textContent=intro[view];
    render();
    if(section==="detail"||section==="method")$(section).scrollIntoView();
    else window.scrollTo(0,0);
  }
  window.addEventListener("hashchange",openView);
  openView();
})();
