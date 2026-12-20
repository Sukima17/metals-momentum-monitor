(()=>{
  "use strict";
  const {$,fmt,signed,tone,action,cn,en,table}=CtaResearch;
  const {both}=CtaLabels;
  const data=window.CTA_SNAPSHOT,research=window.CTA_RESEARCH;
  if(!research||!data||research.priceBuilt!==data.built){$("rows").textContent="行情与研究数据版本不一致，请运行预览刷新脚本。";return}
  const assets=new Map(data.assets.map(a=>[a.symbol,a]));
  const order=["CU0","CAD","HG","AL0","AHD","NI0","NID","ZN0","ZSD","PB0","PBD","SN0","SND","AO0","LC0","AU0","GC","AG0","SI","PT0","XPT","PD0","XPD","SS0","RB0","HC0","HRC","I0","FEF","J0","JM0","SF0","SM0"];
  for(const a of assets.values()){
    // Board grouping only. Preserve the source snapshot and model inputs.
    if(["NI0","SN0","LC0","NID","SND"].includes(a.symbol))a.sector="nonferrous";
    const m=research.assets[a.symbol];a.reports=m.reports;
    for(const r of a.history)r.research=m.rows[r.date];
    a.historyByDate=new Map(a.history.map(r=>[r.date,r]));
  }
  const dates=[...new Set(data.assets.flatMap(a=>a.history.map(r=>r.date)))].sort().reverse();
  $("day").replaceChildren(...dates.map(d=>new Option(d,d)));for(const name of new Set(data.assets.map(a=>a.exchange)))$("market").add(new Option(both(name),name));
  const query=new URLSearchParams(location.search);if(dates.includes(query.get("date")))$("day").value=query.get("date");
  if(["weekly","raw"].includes(query.get("model")))$("model").value=query.get("model");
  if(["mixed","flip"].includes(query.get("signalFilter")))$("signalFilter").value=query.get("signalFilter");
  let selected=assets.has(query.get("symbol"))?query.get("symbol"):"CU0",expanded=null,view="tracker";
  const weeklySymbols=Object.keys(research.weekly.assets).filter(s=>assets.has(s));
  for(const id of weeklySymbols){const a=assets.get(id);$("weekAsset").add(new Option(both(a.name)+" · "+a.exchange,id))}
  if(weeklySymbols.includes(selected))$("weekAsset").value=selected;
  else if(weeklySymbols.includes("CAD"))$("weekAsset").value="CAD";
  const asOf=()=>$("day").value;
  const atDate=(a,date=asOf())=>a?.history.findLast(r=>r.date<=date);
  const filtered=()=>order.filter(id=>assets.has(id)).map(id=>assets.get(id)).filter(a=>(!$("market").value||a.exchange===$("market").value)&&(!$("sector").value||a.sector===$("sector").value));
  const raw=()=>$("model").value==="raw";
  function model(r){
    const m=r?.research;
    if(!m)return {};
    if(raw())return {p:m.raw,d:m.rawD,u:m.ru,l:m.rl,basis:"Price model"};
    if($("model").value==="weekly" && m.w)return {...m.w,basis:"Weekly adjusted",anchor:m.anchor};
    return {p:m.p,d:m.d,u:m.u,l:m.l,basis:m.anchor?"Report anchor":"Price model",anchor:m.anchor};
  }
  const lastBuilt=data.built.slice(0,16).replace("T"," ");$("lastBuilt").textContent=lastBuilt;
  const closeDay=a=>a.history.findLast(r=>Number.isFinite(r.close)&&r.close>0&&Number.isFinite(r.research?.p))?.date;
  function covered(group){
    const days=group.map(closeDay),last=days.filter(Boolean).sort().at(-1);
    return (last||"待核")+" · "+(last?days.filter(d=>d===last).length:0)+"/"+days.length;
  }
  const domestic=data.assets.filter(a=>a.basis==="主连"),outside=data.assets.filter(a=>a.basis!=="主连");
  $("closeCoverage").textContent="国内最新确认收盘 "+covered(domestic)+" 个品种有估算｜海外按各市场收盘："+[...new Set(outside.map(a=>a.zone))].map(z=>( {"Europe/London":"伦敦","America/New_York":"纽约","Asia/Singapore":"新加坡"}[z]||z)+" "+covered(outside.filter(a=>a.zone===z))).join("；");
  const gain=research.audit.gain;
  $("anchorMethod").textContent="有报告时，从当时已发布的最近一期 Kpler 仓位起算，按行情截止日以来连续模型仓位变化的 "+fmt(gain,2)+" 倍调整，限制在 ±100%。单日变化使用同一个报告起点，剔除新报告本身的跳变。缺少可用起点或中途缺行情时，首屏改用纯价格模型并在品种旁标注 Price model。";
  function bar(v,unit,scale,precision=1){
    if(!Number.isFinite(v))return '<span class="tone-flat">—</span>';
    const color=v>=0?"var(--long)":"var(--short)";
    return '<span class="num-with-bar"><span class="d-bar" aria-hidden="true"><i style="'+(v>0?"left":"right")+':50%;width:'+Math.min(50,Math.abs(v)*50/scale)+'%;background:'+color+'"></i></span><span class="d-number '+tone(v)+'">'+signed(v,precision)+unit+'</span></span>';
  }
  function level(q,m,upper){
    if(m.p==null)return "—";
    if(!q)return '<span class="tone-flat">'+(Math.abs(m.p-(upper?100:-100))<.001?"已达上限或下限 · At limit":"扫描范围外 · Outside range")+'</span>';
    return '<span class="level-num '+(q[2]?"level-eq":"")+'">'+fmt(q[0],5)+'</span><small>'+cn[action(m.p,q[1])]+' '+en[action(m.p,q[1])]+' → '+signed(q[1],1)+'%'+(q[2]?" · 平收":"")+'</small>';
  }
  function scenarioText(point,m,side){
    if(!point){
      if(Math.abs(m.p-(side==="上方"?100:-100))<.001)return side+"已达仓位边界。";
      return side+"在收盘价上下 10% 的扫描范围内没有满足条件的价位。";
    }
    return (point[2]?"即使下一交易日平收于 ":side+"关键收盘价 ")+fmt(point[0],5)+"，对应"+cn[action(m.p,point[1])]+"，仓位为 "+signed(point[1],1)+"%。";
  }
  function insight(a,r,m){
    if(m.p==null)return "所选日期缺少足够的历史收盘。";
    const validation=research.audit.holdoutRows.filter(x=>x.symbol===a.symbol&&x.issue<=asOf());
    let sample=validation.length&&!raw()?" 报告起点基准在该品种 "+validation.length+" 期留出报告中的平均绝对误差为 "+fmt(validation.reduce((t,x)=>t+Math.abs(x.error),0)/validation.length,2)+" 个百分点。":"";
    if($("model").value==="weekly")sample=(m.week?" 使用 "+m.week+" 的同市场基金周报（"+m.available+" 起可用），相对基准调整 "+signed(m.impact,2)+" 个百分点。":" 当日没有可配对的同市场周报起点，使用基准估算。")+sample;
    return a.name+"（"+a.exchange+"）在 "+r.date+" 收于 "+fmt(r.close,5)+" "+a.unit+"，估算净仓位 "+signed(m.p,1)+"%"+(m.d==null?"。":"，较上一可比收盘日变化 "+signed(m.d,1)+" 个百分点。")+scenarioText(m.u,m,"上方")+scenarioText(m.l,m,"下方")+(m.anchor?"起点报告发布于 "+m.anchor+"。":"使用纯价格模型。")+sample;
  }
  function prepareSelection(u){
    if(!u.some(a=>a.symbol===selected))selected=u[0]?.symbol;
    return assets.get(selected);
  }
  function overview(observations){
    const count=Math.ceil(observations.length/2);
    const scale=Math.max(10,10*Math.ceil(Math.max(0,...observations.map(o=>Math.abs(o.m.d||0)))/10));
    $("boardScale").textContent="坐标范围 ±100% / ±"+scale+" pp."+($("model").value==="weekly"?" † 已作周报调整。":"");
    const groups=count?[observations.slice(0,count),observations.slice(count)].filter(g=>g.length):[];
    $("snapshotBoard").innerHTML=groups.map(group=>'<table class="snapshot-table"><thead><tr><th>品种<br>Market</th><th>净仓位<br>Net position (%)</th><th>单日变化<br>1D change (pp)</th></tr></thead><tbody>'+group.map(({a,r,m})=>'<tr class="'+(a.symbol===selected?'is-focused':'')+'"><td><button data-pick="'+a.symbol+'">'+both(a.name)+' <small>'+a.exchange+(r&&r.date!==asOf()?' · '+r.date.slice(5):'')+(m.week?' †':m.basis==="Price model"?' *':'')+'</small></button></td><td>'+bar(m.p,"%",100)+'</td><td>'+bar(m.d,"",scale)+'</td></tr>').join("")+'</tbody></table>').join("") || '<p class="empty-note">当前筛选下没有品种。</p>';
    const item=observations.find(o=>o.a.symbol===selected);
    $("snapshotDetail").innerHTML=item?'<div class="snapshot-metrics"><b>'+both(item.a.name)+' · '+item.a.exchange+'</b><span>收盘 Close <strong>'+fmt(item.r?.close,5)+'</strong> '+item.a.unit+'</span><span>上方 Upper <strong>'+level(item.m.u,item.m,true)+'</strong></span><span>下方 Lower <strong>'+level(item.m.l,item.m,false)+'</strong></span></div><p>'+insight(item.a,item.r,item.m)+'</p>':"";
    $("snapshotBoard").querySelectorAll("[data-pick]").forEach(b=>b.onclick=()=>{
      selected=b.dataset.pick;expanded=selected;if(weeklySymbols.includes(selected))$("weekAsset").value=selected;
      board(filtered());if(matchMedia("(max-width:620px)").matches)$("snapshotDetail").scrollIntoView({block:"center"});
    });
  }
  function board(u){
    const focus=prepareSelection(u);
    const observations=u.map(a=>{const r=atDate(a);return {a,r,m:model(r)}});
    overview(observations);
    const v=$("sort").value;
    if(v!=="metal"){
      function rank(o){if(v==="net")return o.m.p??-Infinity;if(v==="change")return Math.abs(o.m.d??NaN)|| (o.m.d===0?0:-Infinity);
        const distances=[o.m.u,o.m.l].filter(Boolean).map(q=>Math.abs(q[0]/o.r.close-1));return distances.length?-Math.min(...distances):-Infinity}
      observations.sort((x,y)=>rank(y)-rank(x));
    }
    const usable=observations.filter(x=>x.m.p!=null),same=usable.filter(o=>o.r.date===asOf());
    $("deskCount").textContent=usable.length+" / "+u.length+" 个市场有估算 · "+same.length+" 个收盘于 "+asOf();
    $("matrixNote").textContent="净仓位按百分比，日变化按百分点。上下方为下一交易日收盘触发的最近研究价位，价位下方显示动作及触发后的净仓位。";
    const rows=observations.map(({a,r,m})=>{
      const chosen=a.symbol===selected,open=expanded===a.symbol;
      const tr='<tr data-market="'+a.symbol+'"'+(chosen?' class="picked"':"")+'><td><button class="instrument-btn" data-symbol="'+a.symbol+'" aria-expanded="'+open+'">'+both(a.name)+'</button><small>'+a.exchange+' · '+a.symbol+' · '+(r?.date.slice(5)||"—")+(m.basis==="Price model"?'<span class="basis-badge">价格模型</span>':'')+'</small></td><td>'+bar(m.p,"%",100)+'</td><td>'+bar(m.d,"",100)+'</td><td class="price-col">'+fmt(r?.close,5)+'<small>'+a.unit+'</small></td><td class="level-col">'+level(m.u,m,true)+'</td><td class="level-col">'+level(m.l,m,false)+'</td></tr>';
      return tr+(open?'<tr class="row-detail"><td colspan="6"><p>'+insight(a,r,m)+'</p><a href="#focus">查看历史图</a> · <a href="#detail">查看三个期限</a></td></tr>':"");
    }).join("");
    $("rows").innerHTML='<table class="position-board"><thead><tr><th>品种<br>Market</th><th>净仓位<br>Net position (%)</th><th>单日变化<br>1D change (pp)</th><th class="price-col">最新收盘<br>Last close</th><th class="level-col">上方触发价<br>Upper close</th><th class="level-col">下方触发价<br>Lower close</th></tr></thead><tbody>'+rows+'</tbody></table>'+(u.length?'':'<p class="empty-note">当前筛选下没有品种。</p>');
    $("rows").querySelectorAll("[data-symbol]").forEach(b=>b.onclick=()=>{
      selected=b.dataset.symbol;expanded=expanded===selected?null:selected;
      if(weeklySymbols.includes(selected))$("weekAsset").value=selected;
      board(u);
    });
    const slot=$("focus");
    slot.replaceChildren();
    if(focus){
      const card=CtaCharts.chart(focus,asOf(),$("window").value,$("priceMode").value,$("model").value);
      const label=document.createElement("label");
      label.className="mini-label history-picker";label.lang="en";label.textContent="Market";
      const picker=document.createElement("select");
      picker.id="historyMarket";picker.setAttribute("aria-label","Historical chart market");
      for(const a of u)picker.add(new Option(a.name+" · "+a.exchange+" · "+a.symbol,a.symbol));
      picker.value=selected;
      picker.onchange=()=>{
        selected=picker.value;expanded=null;board(u);
        $("historyMarket").focus({preventScroll:true});
      };
      label.append(picker);card.querySelector(".chart-code").replaceWith(label);slot.append(card);
    }
    showWeekly();
  }
  function showWeekly(){
    const a=assets.get($("weekAsset").value);
    if(a)CtaResearch.weekly(a,asOf(),research.weekly);
  }
  function signalPositionReading(asset,row,estimate){
    const m=row.research;
    const mean=m.h.map(v=>signed(v,2)).join("、");
    const rawText=row.date+" 的短、中、长期分数分别为 "+mean+"，各占 ⅓，纯价格仓位为 "+signed(m.raw,2)+"%。";
    if(raw())return rawText+" 当前选择纯价格模式，Tracker 净仓位同为 "+signed(estimate.p,2)+"%。";
    if(!m.anchor)return rawText+" 当日缺少可用的报告起点，Tracker 沿用纯价格仓位。";
    const report=asset.reports.find(item=>item.issue===m.anchor);
    const start=atDate(asset,report.end);
    const change=m.raw-start.research.raw;
    const coefficient=row.date>=research.audit.trainEnd?gain:1;
    const anchoredText=" "+m.anchor+" 发布的 Kpler 报告给出 "+signed(report.net,2)+"%。从对应收盘日 "+start.date+" 至所选收盘日，纯价格仓位由 "+signed(start.research.raw,2)+"% 变为 "+signed(m.raw,2)+"%，变化 "+signed(change,2)+" 个百分点。按 "+fmt(coefficient,2)+" 倍计入起点仓位并限制在 ±100%，得到 "+signed(m.p,2)+"%。";
    if(estimate.week)return rawText+anchoredText+" 周报调整后相对基准再变化 "+signed(estimate.impact,2)+" 个百分点，Tracker 净仓位为 "+signed(estimate.p,2)+"%。";
    return rawText+anchoredText+($("model").value==="weekly"?" 当日缺少可比周报，沿用该基准。":"");
  }
  function signals(u){
    const filter=$("signalFilter").value,mode=$("model").value;
    const rows=[],matches=[];
    document.querySelectorAll("[data-reading]").forEach(el=>el.classList.toggle("selected-reading",el.dataset.reading===filter));
    for(const market of u){
      const r=atDate(market),m=r?.research,estimate=model(r);
      const state=CtaContributions.flags(market,r);
      if(filter==="flip"&&!state.flipped.length)continue;
      if(filter==="mixed"&&!state.mixed)continue;
      matches.push(market);
      const label='<button class="table-link" data-symbol="'+market.symbol+'">'+both(market.name)+' · '+market.exchange+'</button><small class="score-caption">'+(r?.date??"—")+'</small>';
      const parts=[0,1,2].map(i=>m?bar(m.h[i]/3,"",100/3,2)+'<small class="score-caption">得分 '+signed(m.h[i],1)+'</small>':"—");
      const adjustments=[];
      if(mode!=="raw")adjustments.push(estimate.anchor?signed(m.p-m.raw,2):"—");
      if(mode==="weekly")adjustments.push(estimate.week?signed(estimate.p-m.p,2):"—");
      rows.push([label,...parts,bar(estimate.p,"%",100,2),signed(m?.raw,2),...adjustments,state.prior?(state.flipped.map(i=>["短期","中期","长期"][i]).join(" / ")||"无变化"):"—"]);
    }
    const adjustments=mode==="raw"?[]:mode==="weekly"?["报告与限幅<br>Report & cap (pp)","周报<br>Weekly (pp)"]:["报告与限幅<br>Report & cap (pp)"];
    const a=matches.length?prepareSelection(matches):null;
    $("signalsTable").innerHTML=table(["品种 / 收盘<br>Market / close","短期 Short <span class='signal-unit'>(pp)</span>","中期 Medium <span class='signal-unit'>(pp)</span>","长期 Long <span class='signal-unit'>(pp)</span>","净仓位<br>Tracker net <span class='signal-unit'>(%)</span>","价格模型<br>Raw exposure (%)",...adjustments,"方向变化<br>Direction change"],rows,"signal-matrix")+(rows.length?"":'<p class="empty-note">没有符合此条件的市场。</p>');
    $("signalsTable").querySelectorAll("button").forEach(b=>{
      b.setAttribute("aria-pressed",String(b.dataset.symbol===a?.symbol));
      b.closest("tr").classList.toggle("picked",b.dataset.symbol===a?.symbol);
      b.onclick=()=>{selected=b.dataset.symbol;signals(u);$("contributionPanel").scrollIntoView({block:"start"})};
    });
    $("focusSelect").replaceChildren(...matches.map(i=>new Option(both(i.name)+" · "+i.exchange+" · "+i.symbol,i.symbol)));
    $("focusSelect").disabled=!a;
    if(a)$("focusSelect").value=a.symbol;
    CtaMap.draw(matches,a,atDate,model,asOf(),id=>{selected=id;signals(u)});
    $("deskCount").textContent=matches.length+" / "+u.length+" 个市场";
    CtaContributions.draw(a,asOf(),model,mode);
    const r=atDate(a),m=r?.research;
    $("ruleTitle").textContent=a?a.name+" · "+a.exchange+" signal attribution":"Signal attribution";
    if(!m){$("signalDetail").textContent="样本不足，暂无当日归因。";$("signalLevels").textContent="";return}
    const labels=["Short · 8/32 EMA & 20d","Medium · 16/64 EMA & 60d","Long · 32/128 EMA & 120d"];
    const estimate=model(r);
    $("signalDetail").innerHTML=table(["Horizon","EMA strength","Momentum strength","Horizon score"],labels.map((n,i)=>[n,signed(m.parts[i][0],1),signed(m.parts[i][1],1),signed(m.h[i],1)]))+'<p class="chart-explanation">'+signalPositionReading(a,r,estimate)+'</p>';
    $("signalLevels").innerHTML='<p class="chart-insight">'+insight(a,r,estimate)+'</p>';
  }
  function projections(u){
    const a=prepareSelection(u);
    CtaPaths.draw(u,a,atDate,model,asOf(),$("model").value,research,id=>{selected=id;projections(u)});
  }
  const descriptions={waves:"比较候选浪型、收盘条件和目标用时。结构分只表示符合的条件数。",warnings:"分别观察趋势减速、P2 反向确认和仓位翻向预报。已变号的仓位单列。",pulse:"看方向持续了多久、哪些信号开始反向，再比较内外盘和市场宽度。",paths:"选择收盘路径，比较不同涨跌幅下的条件仓位与横盘偏移。",tracker:"先看各品种仓位，再看哪些收盘价会引发加仓、减仓或转向。",signals:"比较三个期限的连续趋势强度与方向变化。",charts:"按同一日期查看价格、仓位和三个期限的强度。",audit:"用随后五期 Kpler 报告核对新版，并逐笔查看偏差。"};
  function render(){
    const u=filtered();$("deskCount").textContent=u.length+" 个市场";
    if(view==="pulse"||view==="warnings")CtaPulse.draw(u,asOf(),model,level,symbol=>{
      selected=symbol;$("signalFilter").value="all";location.hash="detail";
    },view);
    if(view==="waves")WaveDesk.draw(u,asOf(),selected,model,s=>{selected=s;render()});
    if(view==="tracker")board(u);
    if(view==="paths")projections(u);
    if(view==="signals")signals(u);
    if(view==="charts"){$("gallery").replaceChildren(...u.map(a=>CtaCharts.chart(a,asOf(),$("window").value,$("priceMode").value,$("model").value)));$("chartCount").textContent=u.length+" 个市场"}
    if(view==="audit")CtaResearch.renderAudit(research.audit,assets,research.subsequent,research.weeklyTrial);
  }
  const paths={waves:"waves",pulse:"pulse",warnings:"warnings",cross:"pulse",breadth:"pulse",projections:"paths",horizonMap:"signals",signals:"signals",detail:"signals",chartbook:"charts",validation:"audit",overview:"tracker",focus:"tracker",levels:"tracker"};
  function openView(){
    const id=location.hash.slice(1)||"overview";if(id==="waveRules")view="waves";else if(id!=="method")view=paths[id]||"tracker";
    for(const el of document.querySelectorAll("[data-views]"))el.hidden=!el.dataset.views.split(" ").includes(view);
    for(const link of document.querySelectorAll("[data-tab]")){if(link.dataset.tab===view)link.setAttribute("aria-current","page");else link.removeAttribute("aria-current")}
    $("methodLink").href=view==="waves"?"#waveRules":"#method";
    $("viewIntro").textContent=descriptions[view];render();
    if(id==="waveRules"){$("waveRules").open=true;$("waveRules").scrollIntoView()}else if(id==="levels")$("matrix").scrollIntoView();else if(["method","detail","focus","horizonMap"].includes(id))$(id).scrollIntoView();else window.scrollTo(0,0);
  }
  for(const id of ["day","model","market","sector","sort","window","priceMode","signalFilter"])$(id).addEventListener("change",render);
  $("focusSelect").onchange=()=>{selected=$("focusSelect").value;signals(filtered())};$("weekAsset").onchange=showWeekly;
  $("contributionWindow").onchange=()=>signals(filtered());
  window.addEventListener("hashchange",openView);openView();
})();
