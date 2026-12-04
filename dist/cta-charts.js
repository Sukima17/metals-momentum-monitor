/* Aligned price and net-exposure panels. All inspection snaps to a source date. */
const CtaCharts = (() => {
  const number = value => Number.isFinite(value) ? value.toLocaleString("en-US",{maximumFractionDigits:4}) : "—";
  const signed = (value, unit="") => Number.isFinite(value) ? (value>0?"+":"")+number(value)+unit : "—";
  const f = n => n.toFixed(2);
  function reading(date,row,report){
    const parts=[date+"。"];
    if(row){
      const move=row.priceChange;
      parts.push("收盘价 "+number(row.close)+(move==null?"。":move===0?"，与上一可比交易日持平。":"，较上一可比交易日"+(move>0?"上涨 ":"下跌 ")+number(Number(Math.abs(move).toFixed(2)))+"%。"));
      if(row.net==null)parts.push("有效收盘价尚未积满 128 个，仓位和趋势带留空。");
      else {
        const position=Math.abs(row.net)<0.0006?"为中性":(row.net>0?"净多 ":"净空 ")+number(Math.abs(row.net))+"%";
        parts.push("连续趋势模型"+position+"。");
        if(row.change){
          const prior=row.net-row.change;
          const action=prior*row.net<0?(row.net>0?"由净空转为净多":"由净多转为净空"):
            row.net===0?"回到中性":row.net>0?(row.change>0?"增加多头敞口":"减少多头敞口"):(row.change>0?"减少空头敞口":"增加空头敞口");
          parts.push("较前一可比交易日"+action+"，净仓位变化 "+signed(row.change)+" 个百分点。");
        }else if(row.change===0)parts.push("净仓位与上一可比交易日持平。");
        const sums=row.research?.h;
        if(sums)parts.push("短、中、长期依次"+sums.map(v=>v>0?"偏多":v<0?"偏空":"中性").join("、")+"。");
      }
    }else parts.push("该市场当天没有收盘价。");
    if(report)parts.push(report.issue+" 发布的 Kpler 报告给出的截止日仓位为 "+signed(report.net,"%")+"。");
    return parts.join("");
  }
  function chart(asset, asOf, months, priceMode, mode="primary") {
    const card=document.createElement("article");
    card.className="panel cta-chart"; card.dataset.symbol=asset.symbol;
    const boundary=new Date(asOf+"T00:00:00Z");
    if(months!=="all") boundary.setUTCMonth(boundary.getUTCMonth()-Number(months));
    const start=months==="all" ? "2026-01-01" : boundary.toISOString().slice(0,10);
    const rows=asset.history.filter(r=>r.date>=start && r.date<=asOf).map(r=>{
      const m=r.research;
      const trial=mode==="weekly"?m?.w:null;
      const estimate=trial||m;
      const anchored=mode!=="raw"&&m?.anchor;
      return {...r,net:m?.raw??null,change:m?.rawD??null,tracked:anchored?estimate.p:null,trackedChange:anchored?estimate.d:null,trial,report:m?.anchor};
    });
    const reports=asset.reports.filter(r=>r.issue<=asOf && r.end>=start && r.end<=asOf);
    const byDate=new Map(rows.map(r=>[r.date,r])), marks=new Map(reports.map(r=>[r.end,r]));
    const dates=[...new Set([...byDate.keys(),...marks.keys()])].sort();
    const latest=rows.at(-1);
    const hasTrial=rows.some(r=>r.trial);
    const trackedLabel=hasTrial?"Weekly-adjusted*":"Report-anchored";
    card.innerHTML='<div class="section-head"><div><p class="eyebrow">'+asset.exchange+'</p><h2 class="chart-title">'+asset.name+'</h2></div><span class="chart-code">'+asset.symbol+'</span></div>';
    if(!dates.length){card.insertAdjacentHTML("beforeend",'<p class="chart-explanation">所选区间没有行情或报告读数。</p>');return card}
    const candles=priceMode==="candle"&&rows.some(r=>Number.isFinite(r.high));
    const priceValues=rows.flatMap(r=>candles&&r.high!=null?[r.low,r.high]:[r.close]);
    const low=priceValues.length?Math.min(...priceValues):0, high=priceValues.length?Math.max(...priceValues):1;
    const pad=Math.max((high-low)*0.065,Math.abs(high)*0.001,0.00001);
    const floor=low-pad, ceiling=high+pad;
    const W=matchMedia("(max-width:540px)").matches?420:600,H=333,L=60,R=W-15,n=dates.length;
    const x=i=>L+(R-L)*(i+.5)/n, yp=v=>141-(v-floor)/(ceiling-floor)*108, yn=v=>213-v*.365;
    const width=Math.min(8,(R-L)/n*.74);
    let svg='<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="'+asset.name+' '+asset.exchange+' price and exposure"><text class="axis-title" x="'+L+'" y="16">Price · '+asset.unit+'</text><text class="axis-title" x="'+L+'" y="166">Net exposure · %</text>';
    for(const value of [floor,(floor+ceiling)/2,ceiling]){
      const y=yp(value);
      svg+='<path d="M'+L+' '+f(y)+'H'+R+'" stroke="var(--line)"/><text x="'+(L-5)+'" y="'+f(y+4)+'" text-anchor="end">'+Number(value.toPrecision(4)).toLocaleString("en-US")+'</text>';
    }
    for(const value of [-100,0,100]){
      const y=yn(value);
      svg+='<path d="M'+L+' '+f(y)+'H'+R+'" stroke="'+(value===0?'var(--line-strong)':'var(--line)')+'"/><text x="'+(L-5)+'" y="'+f(y+4)+'" text-anchor="end">'+value+'</text>';
    }
    const ticks=new Set([0,Math.floor((n-1)/3),Math.floor(2*(n-1)/3),n-1]);
    [...ticks].forEach(i=>{svg+='<text x="'+f(x(i))+'" y="328" text-anchor="'+(i===0?'start':i===n-1?'end':'middle')+'">'+dates[i].slice(5)+'</text>'});
    const paths={up:"",down:"",flat:"",long:"",short:"",zero:"",price:"",tracked:""};
    let dots="", previous=null;
    const heat=new Map();
    ["Short","Medium","Long"].forEach((h,k)=>{svg+='<text x="'+(L-5)+'" y="'+(270+k*16)+'" text-anchor="end">'+h+'</text>'});
    dates.forEach((date,i)=>{
      const row=byDate.get(date), mark=marks.get(date), px=x(i);
      if(i && date.slice(0,4)!==dates[i-1].slice(0,4)) svg+='<path d="M'+f(px)+' 24V251" stroke="var(--line)" stroke-dasharray="4 4"/>';
      if(row){
        const sums=row.research?.h;
        if(sums)sums.forEach((sum,k)=>{
          const score=sum/100,shade=(score>0?"var(--long)":score<0?"var(--short)":"var(--neutral)");
          const opacity=score===0?.22:.25+.7*Math.abs(score),key=shade+"|"+opacity;
          const cell='M'+f(px-(R-L)/n/2)+' '+(260+k*16)+'h'+f((R-L)/n+.04)+'v11h-'+f((R-L)/n+.04)+'Z';
          heat.set(key,(heat.get(key)||"")+cell);
        });
        if(candles && row.open!=null){
          const dir=row.close>row.open?"up":row.close<row.open?"down":"flat";
          const y1=yp(row.open),y2=yp(row.close),top=Math.min(y1,y2),bh=Math.max(.65,Math.abs(y1-y2));
          paths[dir]+='M'+f(px)+' '+f(yp(row.low))+'V'+f(yp(row.high))+'M'+f(px-width/2)+' '+f(top)+'h'+f(width)+'v'+f(bh)+'h-'+f(width)+'Z';
        }else if(candles){
          paths.flat+='M'+f(px-width/2)+' '+f(yp(row.close))+'h'+f(width);
        }else{
          paths.price+=(previous && row.prior===previous.date?'L':'M')+f(px)+' '+f(yp(row.close));
        }
        if(row.net!=null){
          if(row.net===0) paths.zero+='M'+f(px-width/2)+' 213h'+f(width);
          else paths[row.net>0?'long':'short']+='M'+f(px-width/2)+' 213h'+f(width)+'V'+f(yn(row.net))+'h-'+f(width)+'Z';
        }
        if(row.tracked!=null){
          const contiguous=previous && previous.tracked!=null && row.prior===previous.date && previous.report===row.report;
          paths.tracked+=(contiguous?'H'+f(px)+'V':'M'+f(px)+' ')+f(yn(row.tracked));
        }
        previous=row;
      }
      if(mark) dots+='<circle cx="'+f(px)+'" cy="'+f(yn(mark.net))+'" r="3.7" fill="var(--amber)" stroke="#865e14" stroke-width=".9"/>';
    });
    for(const [k,c] of [["up","var(--long)"],["down","var(--short)"],["flat","var(--neutral)"],["price","var(--text)"],["long","var(--long)"],["short","var(--short)"],["zero","var(--neutral)"],["tracked","var(--blue)"]]){
      const line=["price","tracked","zero"].includes(k), bar=k==="long"||k==="short";
      svg+='<path d="'+paths[k]+'" fill="'+(line?"none":c)+'" stroke="'+(bar?"none":c)+'" stroke-width="'+(k==="tracked"?2.1:k==="price"?1.65:.85)+'" opacity="'+(bar?.63:1)+'"/>';
    }
    for(const [key,path] of heat){const [fill,opacity]=key.split("|");svg+='<path d="'+path+'" fill="'+fill+'" opacity="'+opacity+'"/>'}
    svg+=dots+'<line class="guide" y1="24" y2="306"/><circle class="hover-price" r="3.4" fill="var(--text)" stroke="white"/><circle class="hover-net" r="3.4" fill="var(--blue)" stroke="white"/></svg>';
    card.insertAdjacentHTML("beforeend",'<div lang="en" class="chart-meta">'+dates[0]+' to '+dates.at(-1)+' · '+(candles?'Daily OHLC':'Daily close')+'</div><div lang="en" class="chart-plot" tabindex="0" role="group" aria-label="Inspect '+asset.name+' daily observations">'+svg+'</div><div lang="en" class="legend"><span><i class="raw"></i>Price model exposure</span>'+(asset.reports.length&&mode!=="raw"?'<span><i class="tracked"></i>'+trackedLabel+'</span>':'')+(reports.length?'<span><i class="reference"></i>Kpler reading</span>':'')+'</div><output lang="en" class="readout"></output>');
    const model=rows.filter(r=>r.net!=null), first=model[0], last=model.at(-1);
    const ret=rows.length>1?(latest.close/rows[0].close-1)*100:null;
    const move=model.length>1?last.net-first.net:null;
    const basis=asset.symbol==="HRC"?"Yahoo Finance · continuous futures":asset.symbol==="FEF"?"Sina · continuous futures":asset.basis==="CFD"?"Sina · CFD proxy":"Sina · main continuous futures";
    card.insertAdjacentHTML("beforeend",'<div lang="en" class="chart-summary"><span>Window price <b>'+signed(ret,"%")+'</b></span><span>Model change <b>'+signed(move," pp")+'</b></span></div><p lang="en" class="chart-source"><a target="_blank" rel="noreferrer" href="'+asset.source+'">'+basis+'</a> · '+rows.length+' closes · '+reports.length+' Kpler readings'+(first&&rows[0]?.date<first.date?' · Model starts '+first.date:'')+(asset.symbol==="XPD"?' · Kpler venue unspecified':'')+'</p>');
    const explanation=document.createElement("p");
    explanation.className="chart-explanation";
    explanation.textContent="上图看价格，下图以零线区分净多与净空。红绿柱对应连续趋势模型，底部三条色带依次对应短、中、长期。"+(hasTrial?"蓝线计入同市场周报调整，缺少可用周报配对的日期沿用报告起点基准（*）。":mode!=="raw"&&asset.reports.length?"蓝线跟踪报告起点以来的价格模型变化。":"")+(reports.length?"金色圆点表示 Kpler 报告读数。":"当前窗口没有可对照的报告点。");
    const insight=document.createElement("p");
    insight.className="chart-insight";
    card.append(explanation,insight);
    const plot=card.querySelector(".chart-plot"), output=card.querySelector("output");
    let index=n-1;
    function inspect(i){
      index=Math.max(0,Math.min(n-1,i));
      const date=dates[index],r=byDate.get(date),mark=marks.get(date),px=x(index);
      plot.querySelector(".guide").setAttribute("x1",px);plot.querySelector(".guide").setAttribute("x2",px);
      for(const [sel,v,scale] of [[".hover-price",r?.close,yp],[".hover-net",mark?.net??r?.tracked??r?.net,yn]]){
        const dot=plot.querySelector(sel);dot.style.display=Number.isFinite(v)?"":"none";
        if(Number.isFinite(v)){dot.setAttribute("cx",px);dot.setAttribute("cy",scale(v))}
      }
      output.dataset.date=date;
      insight.textContent=reading(date,r,mark)+(r?.trial?" 周报调整后仓位 "+signed(r.tracked,"%")+"，较基准 "+signed(r.trial.impact)+" 个百分点。":"");
      output.textContent=date+' · Close '+number(r?.close)+' '+asset.unit+' ('+signed(r?.priceChange,'%')+')'+
        (candles&&r?.open!=null?' · O/H/L '+[r.open,r.high,r.low].map(number).join(' / '):'')+
        ' · Model '+signed(r?.net,'%')+' ('+signed(r?.change,' pp')+')'+
        (mode!=="raw"&&asset.reports.length?' · '+(r?.trial?'Weekly-adjusted':'Anchored')+' '+signed(r?.tracked,'%')+' ('+signed(r?.trackedChange,' pp')+')':'')+
        (mark?' · Kpler '+signed(mark.net,'%')+' ('+signed(mark.change,' pp')+'), published '+mark.issue:'')+
        (r?.research?.h?' · Short / Medium / Long (score) '+r.research.h.map(v=>signed(Math.round(v))).join(' / '):'');
    }
    const pointer=e=>{const rect=plot.getBoundingClientRect();inspect(Math.round((((e.clientX-rect.left)*W/rect.width-L)/(R-L))*n-.5))};
    plot.onpointermove=pointer;plot.onpointerdown=pointer;
    plot.onkeydown=e=>{const idx={Home:0,End:n-1,ArrowLeft:index-1,ArrowRight:index+1}[e.key];if(idx!=null){e.preventDefault();inspect(idx)}};
    inspect(index);return card;
  }
  return {chart,number,signed};
})();
