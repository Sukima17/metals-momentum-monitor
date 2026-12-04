const CtaSignals = (() => {
  const horizons=[
    {name:"Short",indices:[0,3,6],channels:0},
    {name:"Medium",indices:[1,4,7],channels:1},
    {name:"Long",indices:[2,5]}
  ];
  const fmt=(n,places=1)=>Number.isFinite(n)?n.toLocaleString("en-US",{maximumFractionDigits:places}):"—";
  const signed=(n,places=1)=>Number.isFinite(n)?(n>0?"+":"")+fmt(n,places):"—";
  const direction=v=>v>0?"Long":v<0?"Short":"Flat";
  const tone=v=>v>0?"buy":v<0?"sell":"";
  function sums(row){
    return row?.votes?.length===8 ? horizons.map(h=>h.indices.reduce((s,i)=>s+row.votes[i],0)) : null;
  }
  function target(row,budget){
    const vol=row?.signals?.vol;
    return Number.isFinite(vol)&&vol>0&&Number.isFinite(row.net)?Math.max(-100,Math.min(100,row.net*budget/vol)):null;
  }
  function table(assets,date,indices,filter,select){
    const grid=document.createElement("table");grid.className="audit-table signal-table";
    grid.innerHTML="<thead><tr>"+["Market","Short signal","Medium signal","Long signal","Raw exposure","1-day move","Horizon direction change"].map(n=>"<th>"+n+"</th>").join("")+"</tr></thead><tbody></tbody>";
    for(const a of assets){
      const series=indices.get(a.symbol),r=series.get(date),ss=sums(r);
      const prior=r?.change!=null?sums(series.get(r.prior)):null;
      const flips=ss&&prior?horizons.flatMap((h,i)=>Math.sign(prior[i])!==Math.sign(ss[i])?[h.name+" horizon · "+direction(prior[i])+" → "+direction(ss[i])]:[]):[];
      if(filter==="flip"&&!flips.length)continue;
      if(filter==="mixed"&&!(ss?.some(v=>v>0)&&ss.some(v=>v<0)))continue;
      const tr=grid.tBodies[0].insertRow(),btn=document.createElement("button");
      btn.className="table-link";btn.dataset.symbol=a.symbol;btn.textContent=a.name+" · "+a.exchange;btn.onclick=()=>select(a.symbol);
      tr.insertCell().append(btn);
      horizons.forEach((h,i)=>{const cell=tr.insertCell();if(!ss){cell.textContent="—";return}cell.className=tone(ss[i]);cell.textContent=direction(ss[i])+" "+signed(100*ss[i]/h.indices.length,0)+"%"});
      tr.insertCell().textContent=r?.net==null?"—":signed(r.net)+"%";tr.insertCell().textContent=r?.change==null?"—":signed(r.change)+" pp";
      tr.insertCell().textContent=!prior?"—":flips.join(" / ")||"Unchanged";
    }
    const container=document.getElementById("signalsTable");container.replaceChildren(grid);
    if(!grid.tBodies[0].rows.length)container.append("当前筛选下没有符合条件的信号。");
  }
  function detail(asset,asOf,budget,labels){
    const byId=id=>document.getElementById(id),rows=asset?.history??[],r=rows.findLast(row=>row.date<=asOf);
    const prior=r?.change!=null?rows.find(row=>row.date===r.prior):null;
    byId("ruleTitle").textContent=asset?asset.name+" · "+asset.exchange+" signal attribution":"Signal attribution";
    byId("ruleDate").textContent=r?"所选日期 "+asOf+"，该品种最近有效收盘为 "+r.date+"，收盘价 "+fmt(r.close,4)+" "+asset.unit+"。":"所选范围内暂无行情。";
    const ss=sums(r),prev=sums(prior),s=r?.signals;
    if(!ss||!s){byId("votes").textContent="可比的历史收盘价不足，暂时无法计算趋势信号。";byId("sizing").textContent="暂无可用于估算仓位的信号。";return}
    byId("votes").innerHTML=horizons.map((h,i)=>{
      const count=h.indices.length,score=ss[i]/count*100,contrib=ss[i]*12.5;
      const cells=h.indices.map((k,j)=>{
        let evidence;
        if(j===0)evidence="快慢均线差为 "+signed(s.spread[i],3)+" "+asset.unit+"。差值落在 ±"+fmt(s.band,3)+" 以内时投中性票。";
        else if(j===1)evidence="相对回看期起点，收盘价变动 "+signed(s.momentum[i],2)+"%。";
        else {const [enterHigh,enterLow,exitHigh,exitLow]=s.channels[h.channels];evidence="入场参考区间 "+fmt(enterLow,3)+" 至 "+fmt(enterHigh,3)+"，退出参考区间 "+fmt(exitLow,3)+" 至 "+fmt(exitHigh,3)+" "+asset.unit+"。"}
        const changed=prior&&prior.votes[k]!==r.votes[k]?" · was "+direction(prior.votes[k]):"";
        return '<li><b>'+labels[k]+'</b> <span class="'+tone(r.votes[k])+'">'+direction(r.votes[k])+changed+'</span><small>'+evidence+'</small></li>';
      }).join("");
      return '<section class="horizon-card"><div><b>'+h.name+' horizon</b><strong class="'+tone(ss[i])+'">'+direction(ss[i])+' '+signed(score,0)+'%</strong></div><p>对总仓位贡献 '+signed(contrib)+' 个百分点'+(prev?'，较前一可比日变化 '+signed((ss[i]-prev[i])*12.5)+' 个百分点':'')+'。</p><ul>'+cells+'</ul></section>';
    }).join("");
    const now=target(r,budget),priorTarget=target(prior,budget),diff=now!=null&&priorTarget!=null?now-priorTarget:null;
    const metrics=[["Raw composite",signed(r.net)+"%"],["Realized volatility · 20d",fmt(s.vol,2)+"%"],["Scenario target",now==null?"—":signed(now,2)+"%"],["Target adjustment",diff==null?"—":signed(diff,2)+" pp"]];
    const sizing=now==null?"波动率不足以计算情景仓位。":
      "风险目标为 "+budget+"%，按近 20 日年化波动率 "+fmt(s.vol,2)+"% 缩放后，目标仓位为 "+signed(now,2)+"%。";
    byId("sizing").innerHTML='<div class="sizing-metrics" lang="en">'+metrics.map(([l,v])=>'<div><small>'+l+'</small><b>'+v+'</b></div>').join("")+'</div><p>短、中、长期分别贡献 '+ss.map(n=>signed(n*12.5)).join("、")+' 个百分点，合计得到原始仓位 '+signed(r.net)+'%。'+sizing+'仓位上下限为分配给该品种资金的 ±100%。调整量按同一风险目标比较前后两个可比日，最早在下一交易时段执行。</p>';
  }
  return {horizons,sums,direction,table,detail,target};
})();
