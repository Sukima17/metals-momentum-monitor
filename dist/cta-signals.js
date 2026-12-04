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
      const flips=ss&&prior?horizons.flatMap((h,i)=>Math.sign(prior[i])!==Math.sign(ss[i])?[h.name+" "+direction(prior[i])+" → "+direction(ss[i])]:[]):[];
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
    if(!grid.tBodies[0].rows.length)container.append("No markets match this signal filter.");
  }
  function detail(asset,asOf,budget,labels){
    const byId=id=>document.getElementById(id),rows=asset?.history??[],r=rows.findLast(row=>row.date<=asOf);
    const prior=r?.change!=null?rows.find(row=>row.date===r.prior):null;
    byId("ruleTitle").textContent=asset?asset.name+" · "+asset.exchange+" signal attribution":"Signal attribution";
    byId("ruleDate").textContent=r?"Selected date "+asOf+" · Instrument close "+r.date+" · "+fmt(r.close,4)+" "+asset.unit:"No observation for this selection.";
    const ss=sums(r),prev=sums(prior),s=r?.signals;
    if(!ss||!s){byId("votes").textContent="Insufficient comparable price history for this reading.";byId("sizing").textContent="Sizing unavailable.";return}
    byId("votes").innerHTML=horizons.map((h,i)=>{
      const count=h.indices.length,score=ss[i]/count*100,contrib=ss[i]*12.5;
      const cells=h.indices.map((k,j)=>{
        let evidence;
        if(j===0)evidence="EMA spread "+signed(s.spread[i],3)+" "+asset.unit+"; neutral within ±"+fmt(s.band,3)+".";
        else if(j===1)evidence="Trailing price return "+signed(s.momentum[i],2)+"%.";
        else {const [enterHigh,enterLow,exitHigh,exitLow]=s.channels[h.channels];evidence="Prior entry range "+fmt(enterLow,3)+"–"+fmt(enterHigh,3)+"; exit range "+fmt(exitLow,3)+"–"+fmt(exitHigh,3)+" "+asset.unit+"."}
        const changed=prior&&prior.votes[k]!==r.votes[k]?" · was "+direction(prior.votes[k]):"";
        return '<li><b>'+labels[k]+'</b> <span class="'+tone(r.votes[k])+'">'+direction(r.votes[k])+changed+'</span><small>'+evidence+'</small></li>';
      }).join("");
      return '<section class="horizon-card"><div><b>'+h.name+' horizon</b><strong class="'+tone(ss[i])+'">'+direction(ss[i])+' '+signed(score,0)+'%</strong></div><p>Contribution '+signed(contrib)+' pp'+(prev?' · change '+signed((ss[i]-prev[i])*12.5)+' pp':'')+'</p><ul>'+cells+'</ul></section>';
    }).join("");
    const now=target(r,budget),priorTarget=target(prior,budget),diff=now!=null&&priorTarget!=null?now-priorTarget:null;
    const metrics=[["Raw composite",signed(r.net)+"%"],["Realized volatility · 20d",fmt(s.vol,2)+"%"],["Scenario target",now==null?"—":signed(now,2)+"%"],["Target adjustment",diff==null?"—":signed(diff,2)+" pp"]];
    byId("sizing").innerHTML='<div class="sizing-metrics">'+metrics.map(([l,v])=>'<div><small>'+l+'</small><b>'+v+'</b></div>').join("")+'</div><p>Composite = '+ss.map(n=>signed(n*12.5)).join(" / ")+' pp from the short, medium and long sleeves, summed. Scenario = raw exposure × '+budget+'% / realized volatility, capped at ±100% of assigned capital. Uses 20 close-to-close log returns, sample standard deviation and √252 annualization. The adjustment compares successive targets using the same risk budget; earliest execution is the next session.</p>';
  }
  return {horizons,sums,direction,table,detail,target};
})();
