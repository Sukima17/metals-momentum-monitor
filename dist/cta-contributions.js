const CtaContributions=(()=>{
  const {$,signed,table}=CtaResearch;
  const horizons=["Short","Medium","Long"];
  const cn=["短期","中期","长期"];
  const keys=["Short","Medium","Long","Report & cap","Weekly effect"];
  const colors=["#348b89","#d9953f","#8174ad","#9eacb9","#a65388"];
  const netColor="#15446c";
  const side=v=>v>0?"偏多":v<0?"偏空":"中性";
  function flags(asset,row){
    const h=row?.research?.h;
    const prior=h&&row.change!=null?asset.historyByDate.get(row.prior)?.research?.h:null;
    const mixed=!!h&&h.some(v=>v>0)&&h.some(v=>v<0);
    const flipped=prior?[0,1,2].filter(i=>Math.sign(h[i])!==Math.sign(prior[i])):[];
    return {mixed,flipped,prior};
  }
  function draw(asset,asOf,model,mode){
    const plot=$("contributionPlot"), legend=$("contributionLegend");
    const windowMonths=$("contributionWindow").value;
    const start=new Date(asOf+"T00:00:00Z");
    if(windowMonths!=="all")start.setUTCMonth(start.getUTCMonth()-Number(windowMonths));
    const first=windowMonths==="all"?"2026-01-01":start.toISOString().slice(0,10);
    const rows=(asset?.history||[]).filter(r=>r.date>=first&&r.date<=asOf);
    const points=rows.map(row=>{
      const m=row.research,est=model(row);
      if(!m||!Number.isFinite(est.p))return null;
      const anchored=!!est.anchor;
      const report=anchored?m.p-m.raw:0,weekly=est.week?est.p-m.p:0;
      return {values:[...m.h.map(v=>v/3),report,weekly],net:est.p,raw:m.raw,est};
    });
    for(const id of ["contributionDay","contributionNumbers","contributionReading","contributionFlags","contributionSource","contributionDates"])$(id).replaceChildren();
    plot.replaceChildren();legend.replaceChildren();
    $("reportBridge").hidden=true;
    plot.onpointermove=plot.onpointerdown=plot.onkeydown=null;
    if(!rows.length||!points.some(Boolean)){
      plot.textContent="当前筛选或区间内没有可用的仓位估算。";return;
    }
    $("contributionDates").textContent=rows[0].date+" – "+rows.at(-1).date+" · Daily closes";
    const source=document.createElement("a");source.href=asset.source;source.textContent=asset.name+" · "+asset.exchange+" · "+asset.symbol;
    source.rel="noreferrer";source.target="_blank";$("contributionSource").append(source," · "+rows.length+" closes");
    const active=mode==="raw"?[0,1,2]:mode==="weekly"?[0,1,2,3,4]:[0,1,2,3];
    legend.innerHTML=active.map(i=>'<span><i style="background:'+colors[i]+'"></i>'+keys[i]+'</span>').join("")+'<span><i class="net-key"></i>Net</span>';
    const bounds=[0];
    for(const p of points)if(p){
      bounds.push(p.net,p.values.reduce((s,v)=>s+Math.max(0,v),0),p.values.reduce((s,v)=>s+Math.min(0,v),0));
    }
    const lo=Math.min(-25,Math.floor(Math.min(...bounds)/25)*25),hi=Math.max(25,Math.ceil(Math.max(...bounds)/25)*25);
    const W=matchMedia("(max-width:540px)").matches?420:640,H=260,L=43,R=W-18,T=30,B=222;
    const dx=(R-L)/rows.length,x=i=>L+dx*(i+.5),y=v=>T+(hi-v)*(B-T)/(hi-lo),f=n=>n.toFixed(2);
    let svg='<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="Daily signed horizon contributions and net position"><text x="'+L+'" y="16">Contribution (pp) · Net position (%)</text>';
    const step=hi-lo>150?50:25;
    for(let tick=Math.ceil(lo/step)*step;tick<=hi;tick+=step){
      svg+='<line x1="'+L+'" x2="'+R+'" y1="'+y(tick)+'" y2="'+y(tick)+'" stroke="'+(tick===0?'#758b9c':'#d6e4ec')+'"/><text x="'+(L-5)+'" y="'+(y(tick)+4)+'" text-anchor="end">'+tick+'</text>';
    }
    const width=Math.max(.4,Math.min(15,dx*.78));
    let line="",previous=false;
    for(let i=0;i<rows.length;i++){
      const p=points[i];if(!p){previous=false;continue}
      let pos=0,neg=0;
      for(const k of active){
        const val=p.values[k],base=val>=0?pos:neg,top=base+val;
        if(val!==0)svg+='<rect x="'+f(x(i)-width/2)+'" width="'+f(width)+'" y="'+f(Math.min(y(base),y(top)))+'" height="'+f(Math.abs(y(base)-y(top)))+'" fill="'+colors[k]+'"/>';
        if(val>=0)pos=top;else neg=top;
      }
      line+=(previous&&rows[i].change!=null?' L':' M')+f(x(i))+' '+f(y(p.net));
      if(!previous||rows[i].change==null)svg+='<circle cx="'+f(x(i))+'" cy="'+f(y(p.net))+'" r="1.7" fill="'+netColor+'"/>';
      previous=true;
    }
    for(const i of [...new Set([0,Math.floor((rows.length-1)/2),rows.length-1])]){
      const align=i===0?"start":i===rows.length-1?"end":"middle";
      svg+='<text x="'+x(i)+'" y="'+(B+21)+'" text-anchor="'+align+'">'+rows[i].date+'</text>';
    }
    plot.innerHTML=svg+'<path d="'+line+'" fill="none" stroke="'+netColor+'" stroke-width="2.5" stroke-linejoin="round"/><line class="inspect-guide" y1="'+T+'" y2="'+B+'" stroke="'+netColor+'" stroke-dasharray="3 3"/><circle class="inspect-net" r="4" stroke="white" fill="'+netColor+'"/></svg>';
    let current;
    function inspect(i){
      current=Math.max(0,Math.min(i,rows.length-1));
      const r=rows[current],p=points[current],guide=plot.querySelector(".inspect-guide"),dot=plot.querySelector(".inspect-net");
      guide.setAttribute("x1",x(current));guide.setAttribute("x2",x(current));dot.style.display=p?"":"none";
      $("contributionDay").textContent=r.date;
      $("reportBridge").hidden=true;
      if(!p){
        $("contributionNumbers").textContent="No estimate";$("contributionReading").textContent="该收盘日缺少可用估算。";$("contributionFlags").textContent="";return;
      }
      dot.setAttribute("cx",x(current));dot.setAttribute("cy",y(p.net));
      const cells=keys.slice(0,3).map((n,i)=>[n+" horizon",signed(r.research.h[i],2),signed(p.values[i],2)+" pp"]);
      cells.push(["Price model","",signed(p.raw,2)+"%"]);
      if(mode!=="raw")cells.push(["Report & cap","",p.est.anchor?signed(p.values[3],2)+" pp":"—"]);
      if(mode==="weekly")cells.push(["Weekly effect","",p.est.week?signed(p.values[4],2)+" pp":"—"]);
      cells.push(["Net position","",signed(p.net,2)+"%"]);
      $("contributionNumbers").innerHTML=table(["Component","Score","Contribution / total"],cells);
      const strongest=p.values.slice(0,3).reduce((best,v,i,arr)=>Math.abs(v)>Math.abs(arr[best])?i:best,0);
      const part=p.values[strongest];
      const priceReading=part===0?"三个期限均为中性。":cn[strongest]+"的价格贡献绝对值最大，为 "+signed(part,2)+" 个百分点。";
      $("contributionReading").textContent=priceReading+(p.est.anchor?"报告起点取自 "+p.est.anchor+"；报告与限幅合计调整 "+signed(p.values[3],2)+" 个百分点。":"当日按纯价格仓位估算。")+(mode==="weekly"?(p.est.week?"周报再调整 "+signed(p.values[4],2)+" 个百分点。":"当日没有可用的周报配对。"):"")+" 各项先按原精度合计，再四舍五入显示。";
      if(p.est.anchor){
        const report=asset.reports.find(item=>item.issue===p.est.anchor);
        const base=asset.history.findLast(item=>item.date<=report.end);
        const gain=r.date>=window.CTA_RESEARCH.audit.trainEnd?window.CTA_RESEARCH.audit.gain:1;
        const changes=r.research.h.map((value,i)=>gain*(value-base.research.h[i])/3);
        const uncapped=report.net+gain*(p.raw-base.research.raw);
        $("reportBridge").hidden=false;
        $("reportBridgeText").textContent="以 "+base.date+" 对应的报告总仓位 "+signed(report.net,2)+"% 为起点。至 "+r.date+"，各期限分数变化按权重和模型系数折算为："+changes.map((v,i)=>cn[i]+" "+signed(v,2)).join("、")+" 个百分点。限幅修正 "+signed(r.research.p-uncapped,2)+" 个百分点"+(p.est.week?"，周报再调整 "+signed(p.values[4],2)+" 个百分点":"")+"，得到净仓位 "+signed(p.net,2)+"%。";
      }
      const state=flags(asset,r);
      const agreement=state.mixed?"期限分歧：":"期限无分歧：";
      const shifts=state.prior?(state.flipped.length?"方向变化："+state.flipped.map(i=>cn[i]+"由"+side(state.prior[i])+"转为"+side(r.research.h[i])).join("，")+"。":"与上一可比收盘相比，各期限方向未变。"):"缺少可比前值，无法判断方向变化。";
      $("contributionFlags").textContent=agreement+r.research.h.map((v,i)=>cn[i]+side(v)).join("、")+"。"+shifts;
    }
    function pointer(e){const rect=plot.querySelector("svg").getBoundingClientRect();inspect(Math.floor(((e.clientX-rect.left)*W/rect.width-L)/dx))}
    plot.onpointermove=pointer;plot.onpointerdown=pointer;
    plot.onkeydown=e=>{
      const next={ArrowLeft:current-1,ArrowRight:current+1,Home:0,End:rows.length-1};
      if(e.key in next){e.preventDefault();inspect(next[e.key])}
    };
    inspect(rows.length-1);
  }
  return {draw,flags,horizons};
})();
