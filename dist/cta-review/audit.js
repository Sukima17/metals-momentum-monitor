(() => {
  const data=window.CTA_AUDIT,$=id=>document.getElementById(id), events=["Hit","Miss","False alarm","Wrong direction","Both flat"];
  const fmt=(v,n=2)=>Number.isFinite(v)?v.toFixed(n):"—",sign=v=>Number.isFinite(v)?(v>0?"+":"")+v:"—";
  const avg=vs=>vs.length?vs.reduce((a,b)=>a+b,0)/vs.length:null;
  const origin=()=>$("mode").value==="origin",daily=()=>$("horizon").value==="day";
  const key=()=>origin()?"origin":"estimate",eventKey=()=>origin()?"originEvent":daily()?"dayEvent":"intervalEvent";
  const scoped=()=>data.rows.filter(r=>$("scope").value==="all"||r.core===($("scope").value==="core"));
  const valid=rs=>rs.filter(r=>r[eventKey()]!=null);
  const mae=(rs,k)=>avg(rs.map(r=>Math.abs(r[k]-r.ref)));
  const counts=rs=>events.map(e=>rs.filter(r=>r[eventKey()]===e).length);
  function options(select,items){select.replaceChildren(...items.map(([v,t])=>new Option(t,v)))}
  function table(id,headers,rows){
    const t=$(id);t.replaceChildren();const head=t.createTHead().insertRow(),body=t.createTBody();
    for(const h of headers){const th=document.createElement("th");th.textContent=h;th.scope="col";head.append(th)}
    for(const row of rows){const tr=body.insertRow();for(const item of row){const cell=tr.insertCell();if(item instanceof Node)cell.append(item);else cell.textContent=item??"—"}}
  }
  function stats(rs){
    const v=valid(rs),[hit,miss,alarm,wrong]=counts(v);
    const cards=[["Position MAE · pp",fmt(mae(v,key()))],["Hold MAE · pp",fmt(mae(v,"hold"))],["Hits / actual moves",hit+" / "+(hit+miss+wrong)],["Miss / false alarm / wrong",[miss,alarm,wrong].join(" / ")]];
    $("stats").innerHTML=cards.map(([l,n])=>"<div><small>"+l+"</small><b>"+n+"</b></div>").join("");
  }
  function timeline(rs){
    const points=data.pairs.map(p=>{const v=valid(rs.filter(r=>r.end===p.end));return {d:p.end,m:mae(v,key()),b:mae(v,"hold"),n:v.length}});
    const top=Math.max(10,Math.ceil(Math.max(...points.flatMap(p=>[p.m||0,p.b||0]))/10)*10);
    const x=i=>38+i*77,y=v=>127-v/top*106;
    let svg='<svg viewBox="0 0 1000 155" role="group" aria-label="Position MAE by report, in percentage points">';
    for(let j=0;j<=4;j++){const v=top*j/4;svg+='<path stroke="var(--line)" d="M36 '+y(v)+'H980"/><text x="29" y="'+(y(v)+4)+'" text-anchor="end">'+v+'</text>'}
    for(const [k,color] of [["b","var(--neutral)"],["m","var(--blue)"]]){
      let path="";points.forEach((p,i)=>{if(p[k]!=null)path+=(i&&points[i-1][k]!=null?"L":"M")+x(i)+" "+y(p[k])});
      svg+='<path stroke="'+color+'" fill="none" stroke-width="2.5" d="'+path+'"/>';
      points.forEach((p,i)=>{if(p[k]!=null)svg+='<circle tabindex="0" role="button" data-i="'+i+'" aria-label="'+p.d+' '+(k==="m"?"Model":"Hold")+' '+fmt(p[k])+' pp" fill="'+color+'" cx="'+x(i)+'" cy="'+y(p[k])+'" r="5"/>'});
    }
    points.forEach((p,i)=>svg+='<text x="'+x(i)+'" y="149" text-anchor="middle">'+p.d.slice(5)+'</text>');
    $("timeline").innerHTML=svg+"</svg>";
    const show=i=>{
      const p=points[i];
      $("chartTip").textContent=p.d+" · Model (blue) "+fmt(p.m)+" pp · Hold (grey) "+fmt(p.b)+" pp · "+p.n+" observations";
      if(!p.n){$("auditReading").textContent=p.d+" 这一期在所选范围内没有可评分的记录。";return}
      const gap=p.m-p.b;
      const comparison=gap===0?"与沿用上期仓位的误差相同。":"比沿用上期仓位"+(gap<0?"少":"多")+" "+fmt(Math.abs(gap))+" 个百分点。";
      $("auditReading").textContent=p.d+" 这一期有 "+p.n+" 笔可比记录。模型平均绝对误差为 "+fmt(p.m)+" 个百分点，"+comparison;
    };
    for(const dot of $("timeline").querySelectorAll("circle")){
      const i=+dot.dataset.i;dot.onfocus=dot.onpointerenter=()=>show(i);
      dot.onclick=()=>{$("issue").value=points[i].d;$("event").value="*";detail();$("detail").scrollIntoView()};
      dot.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();dot.onclick()}};
    }show(points.length-1);
  }
  function coverageNote(row){
    const note=row.reason||(daily()?row.dayReason:"");
    if(note==="No new market close on the chart date")return "该市场在图表日期没有新收盘价";
    if(note==="First appearance; no prior anchor")return "首次出现在报告中，缺少上一期仓位";
    return note||"";
  }
  function detail(){
    const issue=$("issue").value,sym=$("asset").value,outcome=$("event").value,k=key(),e=eventKey();
    const rs=scoped().filter(r=>(issue==="*"||r.end===issue)&&(sym==="*"||r.symbol===sym)&&(outcome==="*"||(r[e]??"Missing")===outcome)).sort((a,b)=>b.end.localeCompare(a.end)||Math.abs(b.error??0)-Math.abs(a.error??0));
    $("detailCount").textContent="共 "+rs.length+" 条，"+valid(rs).length+" 条可评分";
    table("records",["Instrument","Period","Prior report %","Origin %","Tracked %","Reported %","Error pp","Forecast move pp","Actual move pp","Outcome","Last price","Report cutoff","PDF page","Coverage note"],rs.map(r=>[
      r.name+" · "+r.symbol,r.start.slice(5)+" → "+r.end.slice(5),sign(r.seed),sign(r.origin),sign(r.estimate),sign(r.ref),sign(r[k]!=null?r[k]-r.ref:null),
      sign(origin()?r.originMove:daily()?r.dayForecast:r.move),sign(daily()?r.refDay:r.actualMove),r[e],r.priceEnd,r.targetEnd,r.targetPage,coverageNote(r)]));
    if(issue!=="*"){$("proofIssue").value=issue;proof()}
  }
  function instrumentSummary(rs){
    const groups=new Map();for(const r of rs){if(!groups.has(r.symbol))groups.set(r.symbol,[]);groups.get(r.symbol).push(r)}
    const rows=[...groups.values()].map(group=>{
      const v=valid(group),r=group[0],button=document.createElement("button");button.className="table-link";button.textContent=r.name+" · "+r.symbol;
      button.onclick=()=>{$("issue").value="*";$("asset").value=r.symbol;$("event").value="*";detail();$("detail").scrollIntoView()};
      return {error:mae(v,key()),cells:[button,r.venue,v.length,fmt(avg(v.map(r=>r[key()]-r.ref))),fmt(mae(v,key())),fmt(mae(v,"hold")),...counts(v)]};
    }).sort((a,b)=>(b.error??-1)-(a.error??-1));
    table("assets",["Instrument","Exchange","Scored","Mean error pp","MAE pp","Hold MAE pp",...events],rows.map(r=>r.cells));
  }
  function proof(){
    const pair=data.pairs.find(p=>p.end===$("proofIssue").value);if(!pair)return;
    $("proof").innerHTML=[pair.start,pair.end].map((d,i)=>{
      const r=data.reports.find(x=>x.date===d);
      const label=i?"本期核验":"上期起点";
      const guide=i?"对照上期同一行的净仓位，可判断这段时间是加多、加空还是减仓。":"取各品种净仓位作为这一区间的起点。右栏只反映报告所列的单日变化。";
      return '<figure><a href="charts/'+d+'.svg" target="_blank" rel="noopener"><img src="charts/'+d+'.svg" alt="'+d+' 报告的各品种净仓位和单日变化"></a><figcaption><b>'+label+'</b>　报告发布于 '+d+'，行情截止于 '+r.end+'。'+guide+'</figcaption></figure>';
    }).join("");
    $("archive").replaceChildren();
    for(const [label,file,hash] of [["起点预测留档",pair.originFile,pair.originSHA],["逐日跟踪留档",pair.file,pair.sha]]){
      const p=document.createElement("p"),a=document.createElement("a");a.textContent=label+" (JSON)";a.href="预测留档/"+file;a.download=file;p.append(a," · SHA-256 "+hash);p.style.overflowWrap="anywhere";$("archive").append(p);
    }
  }
  function render(){
    if(origin())$("horizon").value="interval";$("horizon").disabled=origin();
    const rs=scoped(),symbols=new Map(rs.map(r=>[r.symbol,r.name])),old=$("asset").value;
    options($("asset"),[["*","All instruments"],...[...symbols].map(([s,n])=>[s,n+" · "+s]).sort((a,b)=>a[1].localeCompare(b[1]))]);
    if(symbols.has(old))$("asset").value=old;
    stats(rs);timeline(rs);instrumentSummary(rs);detail();
  }
  const periods=data.pairs.map(p=>[p.end,p.end]).reverse();options($("issue"),[["*","All periods"],...periods]);$("issue").value=periods[0][0];options($("proofIssue"),periods);
  options($("event"),[["*","All outcomes"],...[...events,"Missing"].map(c=>[c,c])]);
  for(const k of ["mode","horizon","scope"])$(k).onchange=render;
  for(const k of ["issue","event","asset"])$(k).onchange=detail;
  $("proofIssue").onchange=proof;render();
})();
