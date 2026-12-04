(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const data = window.CTA_SNAPSHOT;
  if (!data?.assets?.length) {
    $("rows").textContent = "仓位快照未载入，请重新打开完整预览。";
    return;
  }
  let assets = [], indices = new Map();
  const groups = [
    ["CU0","CAD","HG"], ["AL0","AHD"], ["NI0","NID"], ["ZN0","ZSD"], ["PB0","PBD"],
    ["SN0","SND"], ["AO0"], ["LC0"], ["AU0","GC"], ["AG0","SI"], ["PT0","XPT"],
    ["PD0","XPD"], ["SS0"], ["RB0"], ["HC0","HRC"], ["I0","FEF"], ["J0"], ["JM0"], ["SF0"], ["SM0"]
  ].flat();
  let selected = "CU0";
  let visible = [];
  let chart = null;
  const signed = n => n == null ? "—" : (n > 0 ? "+" : n < 0 ? "−" : "") + Math.abs(n);
  const tone = n => n > 0 ? "positive" : n < 0 ? "negative" : "";
  const exact = (a, d = $("day").value) => indices.get(a.symbol).get(d);
  const price = n => n.toLocaleString("zh-CN", {maximumFractionDigits:4});
  const label = (n, unit) => n == null ? "—" : signed(n) + unit;
  function element(tag, className, content) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (content !== undefined) node.textContent = content;
    return node;
  }
  function selectModel() {
    const tracked = $("model").value==="tracked";
    const market=$("market").value, date=$("day").value;
    assets=tracked ? data.assets.filter(a=>data.anchor.markets[a.symbol]).map(a=>({...a,
      history:a.history.filter(r=>r.tracked!=null).map(r=>({...r,net:r.tracked,change:r.trackedChange}))
    })) : data.assets;
    const dates=[...new Set(assets.flatMap(a=>a.history.map(r=>r.date)))].filter(d=>!tracked||d>=data.anchor.report).sort().reverse();
    indices=new Map(assets.map(a=>[a.symbol,new Map(a.history.map(r=>[r.date,r]))]));
    $("day").replaceChildren(...dates.map(d=>new Option(d,d)));
    if(dates.includes(date)) $("day").value=date;
    const venues=[...new Set(assets.map(a=>a.exchange))];
    $("market").replaceChildren(new Option("全部市场",""),...venues.map(v=>new Option(v,v)));
    if(venues.includes(market)) $("market").value=market;
    $("modelNote").textContent=tracked ? "以上次核验报告（"+data.anchor.report+"）为起点，逐日累加八规则模型的仓位变化，限定在 ±100%。" : "八条趋势规则的净方向。+100% 表示八条规则全部看多，−100% 表示全部看空。";
    render();
  }
  $("foot").textContent = "日线收盘模型 · 快照生成于 " + data.built.replace("T"," ").slice(0,19) + "（北京时间）";
  document.querySelector(".method-link").addEventListener("click", () => { $("method").open = true; });

  function metric(n, domain, unit) {
    const cell = element("span","metric");
    const track = element("span","track");
    if (n === 0) track.append(element("i","zero"));
    else if (n != null) {
      const bar = element("i","bar " + (n > 0 ? "long-fill" : "short-fill"));
      bar.style[n > 0 ? "left" : "right"] = "50%";
      bar.style.width = (Math.abs(n) / domain * 50) + "%";
      track.append(bar);
    }
    cell.append(track, element("strong",tone(n),label(n,unit)));
    return cell;
  }
  function render() {
    const day = $("day").value;
    visible = assets.filter(a => (!$("sector").value || a.sector === $("sector").value)
                            && (!$("market").value || a.exchange === $("market").value));
    const sort = $("sort").value;
    const value = a => {
      const r = exact(a);
      if (sort === "change") return r?.change == null ? -Infinity : Math.abs(r.change);
      if (sort === "net") return r?.net ?? -Infinity;
      return 0;
    };
    visible.sort((a,b) => value(b)-value(a) || groups.indexOf(a.symbol)-groups.indexOf(b.symbol));
    if (!visible.some(a => a.symbol === selected)) selected = visible[0]?.symbol;
    const matched = visible.flatMap(a => exact(a) || []);
    $("coverage").replaceChildren(document.createTextNode(String(matched.length)),element("span","","/ " + visible.length));
    $("long").textContent = matched.filter(r => r.net > 0).length;
    $("short").textContent = matched.filter(r => r.net < 0).length;
    const comparable = matched.filter(r => r.change != null);
    $("moved").replaceChildren(document.createTextNode(String(comparable.filter(r => r.change !== 0).length)),
                              element("span","","/ " + comparable.length));
    const maxMove = Math.max(0,...assets.map(a => Math.abs(exact(a)?.change ?? 0)));
    const scale = [25,50,100,200].find(v => v >= maxMove);
    $("negLimit").textContent = "−" + scale; $("posLimit").textContent = "+" + scale;
    const nodes = visible.map(a => {
      const r = exact(a);
      const row = element("button","market-row grid");
      row.type = "button"; row.dataset.symbol = a.symbol;
      row.setAttribute("aria-pressed", String(a.symbol === selected));
      const id = element("span");
      id.append(element("b","",a.name), element("small","",a.exchange + " · " + a.symbol + (a.basis === "CFD" ? " CFD" : "")));
      row.append(id,metric(r?.net,100,"%"),metric(r?.change,scale,""));
      row.title = [day, a.name, "估算 " + label(r?.net,"%"), "变化 " + label(r?.change," 个百分点"),
                   r?.prior ? "前次观测 " + r.prior : "无可比前值"].join(" · ");
      row.setAttribute("aria-label",row.title);
      row.addEventListener("click", () => {
        selected = a.symbol;
        for (const sibling of $("rows").children) sibling.setAttribute("aria-pressed",String(sibling === row));
        detail();
        if (matchMedia("(max-width:760px)").matches) $("detail").scrollIntoView({block:"start"});
      });
      return row;
    });
    $("rows").replaceChildren(...nodes);
    $("empty").hidden = nodes.length !== 0;
    detail();
  }
  function detail() {
    const a = visible.find(x => x.symbol === selected);
    chart = null;
    $("detail").hidden = !a;
    if (!a) return;
    const day = $("day").value, r = exact(a), available = a.history.filter(v => v.date <= day);
    $("assetName").textContent = a.name;
    $("assetMeta").textContent = [a.exchange,a.symbol,a.basis === "CFD" ? "CFD 价格代理" : a.basis,day].join(" · ");
    $("detailBody").hidden = !r; $("missing").hidden = !!r;
    const href = element("a","",a.symbol==="HRC"?"Yahoo Finance 行情":"新浪行情");
    href.href = a.source; href.target = "_blank"; href.rel = "noreferrer";
    const stamp = a.retrieved ? a.retrieved.replace("T"," ").slice(0,16) + " 北京时间" : "未知";
    $("provenance").replaceChildren(href,document.createTextNode(" · " + (a.mode || "行情待核") + " · 抓取于 " + stamp));
    if (!r) {
      $("missing").textContent = a.error || (available.length ? "所选日期无有效仓位。前次读数 " + available.at(-1).date : "所选日期缺少完成预热的模型观测。");
      return;
    }
    $("assetNet").textContent = label(r.net,"%"); $("assetNet").className = tone(r.net);
    $("assetChange").textContent = label(r.change," pp"); $("assetChange").className = tone(r.change);
    const anchor=data.anchor.markets[a.symbol];
    const origin=$("model").value==="tracked"&&anchor ? "　起点 "+anchor.end+"　"+label(anchor.net,"%") : "";
    $("comparison").textContent = (r.change == null ? "缺少可比的前一交易日仓位" :
      "前一交易日 " + r.prior + "　" + label(r.net-r.change,"%")) +origin;
    $("tally").textContent = [1,0,-1].map((v,i) => r.votes.filter(n => n === v).length + [" 多"," 平"," 空"][i]).join(" / ");
    $("votes").replaceChildren(...r.votes.map((v,i) => {
      const div = element("div","vote");
      div.append(element("span","",data.rules[i]),element("b",tone(v),v > 0 ? "多" : v < 0 ? "空" : "平"));
      return div;
    }));
    drawHistory(available.slice(-60),a);
  }

  const svgNS = "http://www.w3.org/2000/svg";
  function svgNode(tag, attrs, content) {
    const item = document.createElementNS(svgNS,tag);
    for (const [name,v] of Object.entries(attrs)) item.setAttribute(name,v);
    if (content != null) item.textContent = content;
    return item;
  }
  function drawHistory(history, asset) {
    const left = 33, right = 314, top = 10, bottom = 110;
    const x = i => history.length === 1 ? right : left + (right-left)*i/(history.length-1);
    const y = n => top + (100-n)*(bottom-top)/200;
    const svg = svgNode("svg",{viewBox:"0 0 322 136",role:"img","aria-label":"最近至多 60 个有效观测的净仓位"});
    for (const n of [100,0,-100]) {
      svg.append(svgNode("line",{x1:left,x2:right,y1:y(n),y2:y(n),stroke:n === 0 ? "#8499a8" : "#dce5ea"}),
                 svgNode("text",{x:left-3,y:y(n)+3,"text-anchor":"end"},signed(n)));
    }
    let path = "M " + x(0) + " " + y(history[0].net);
    for (let i=1; i<history.length; i++) {
      path += (history[i].change == null ? " M " + x(i) + " " : " H " + x(i) + " V ") + y(history[i].net);
      if (history[i].date.slice(0,4) !== history[i-1].date.slice(0,4))
        svg.append(svgNode("line",{x1:x(i),x2:x(i),y1:top,y2:bottom,stroke:"#e0e7eb","stroke-dasharray":"2 3"}));
    }
    svg.append(svgNode("path",{d:path,fill:"none",stroke:"#195775","stroke-width":2.4}));
    svg.append(svgNode("text",{x:left,y:129},history[0].date.slice(5)));
    if (history.length>1) svg.append(svgNode("text",{x:right,y:129,"text-anchor":"end"},history.at(-1).date.slice(5)));
    const guide = svgNode("line",{y1:top,y2:bottom,stroke:"#56798e","stroke-dasharray":"3 3"});
    const dot = svgNode("circle",{r:3.5,fill:"#195775",stroke:"white","stroke-width":1.5});
    svg.append(guide,dot); $("plot").replaceChildren(svg);
    function inspect(i) {
      i = Math.max(0,Math.min(history.length-1,i));
      chart.index = i;
      guide.setAttribute("x1",x(i)); guide.setAttribute("x2",x(i));
      dot.setAttribute("cx",x(i)); dot.setAttribute("cy",y(history[i].net));
      $("readout").textContent = history[i].date + "　" + label(history[i].net,"%") + "　收 " + price(history[i].close) + " " + asset.unit;
    }
    function pointer(event) {
      const rect = svg.getBoundingClientRect();
      const px = (event.clientX-rect.left)*322/rect.width;
      inspect(Math.round((px-left)/(right-left)*(history.length-1)));
    }
    svg.addEventListener("pointermove",pointer);
    svg.addEventListener("pointerdown",pointer);
    chart = {inspect,index:0,length:history.length};
    inspect(history.length-1);
  }
  $("plot").addEventListener("keydown",e => {
    if (!chart) return;
    const target = {ArrowLeft:chart.index-1,ArrowRight:chart.index+1,Home:0,End:chart.length-1}[e.key];
    if (target !== undefined) {e.preventDefault();chart.inspect(target);}
  });
  for (const id of ["day","sector","market","sort"]) $(id).addEventListener("change",render);
  $("model").addEventListener("change",selectModel);
  selectModel();
})();
