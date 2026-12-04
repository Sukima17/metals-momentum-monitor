const CtaResearch=(()=>{
  const $=id=>document.getElementById(id);
  const finite=Number.isFinite;
  const fmt=(n,k=1)=>finite(n)?n.toLocaleString("en-US",{maximumFractionDigits:k}):"—";
  const signed=(n,k=1)=>finite(n)?(n>0?"+":"")+fmt(n,k):"—";
  const nearZero=v=>Math.abs(v)<0.0006;
  const tone=v=>v>0?"tone-up":v<0?"tone-down":"tone-flat";
  const cn={flat:"平仓至中性",long:"转多",short:"转空",addLong:"加多",addShort:"加空",cutLong:"减多",cutShort:"减空",hold:"持平"};
  const en={flat:"To flat",long:"Turn long",short:"Turn short",addLong:"Add long",addShort:"Add short",cutLong:"Reduce long",cutShort:"Reduce short",hold:"Hold"};
  function action(a,b){
    if(nearZero(a-b))return "hold";
    if(nearZero(b))return "flat";
    if(b>0)return a<=0?"long":b>a?"addLong":"cutLong";
    return a>=0?"short":b<a?"addShort":"cutShort";
  }
  function measure(label,value){return "<div><small>"+label+"</small><b>"+value+"</b></div>"}
  function table(headers,rows,cls=""){
    return '<div class="audit-scroll"><table class="compact-table '+cls+'"><thead><tr>'+headers.map(t=>"<th>"+t+"</th>").join("")+'</tr></thead><tbody>'+rows.map(row=>"<tr>"+row.map(v=>"<td>"+v+"</td>").join("")+"</tr>").join("")+"</tbody></table></div>";
  }
  const dir=(v,band)=>Math.abs(v)<band?0:Math.sign(v);
  function event(pred,actual,band){
    if(!finite(pred)||!finite(actual))return "Missing";
    const a=dir(pred,band),b=dir(actual,band);
    return a===b?(a?"Hit":"Both flat"):a===0?"Miss":b===0?"False alarm":"Opposite";
  }
  function weeklyComparison(records){
    const groups=[["CFTC · Managed Money","cftc"],["LME · Investment Funds","lme"]];
    const rows=groups.map(([label,source])=>{
      const group=records.filter(r=>r.source===source);
      if(!group.length)return [label,0,"—","—","—","—","—"];
      let baseline=0,adjusted=0,better=0,worse=0;
      for(const r of group){
        const old=Math.abs(r.baseline-r.actual),trial=Math.abs(r.adjusted-r.actual);
        baseline+=old;adjusted+=trial;
        if(trial<old-.001)better++;
        if(trial>old+.001)worse++;
      }
      return [label,group.length,fmt(baseline/group.length,2),fmt(adjusted/group.length,2),better,worse,group.length-better-worse];
    });
    return '<h3 lang="en">Weekly adjustment versus Kpler</h3>'+table(["Source","Pairs","Baseline MAE (pp)","Adjusted MAE (pp)","Improved","Worse","Tied"],rows,"wide-audit")+
      '<p class="chart-explanation">每一组都用相同品种、相同日期和上一期报告起点。平均绝对误差越低，估算越接近 Kpler。差别在 0.001 个百分点以内计为持平。因子权重固定为 0.5，五期历史报告用于回看；判断能否用于默认估算，还要看随后发布的报告。</p>';
  }
  function renderAudit(a,assets,later,weeklyTrial){
    const h=a.holdout,c=h.continuous,l=h.legacy,hold=h.hold;
    const labels={continuous:"Continuous tracker",legacy:"Eight-rule tracker",hold:"Hold last report"};
    const rows=Object.entries(h).map(([k,v])=>[labels[k],v.n,fmt(v.mae,2),v.intervalEvents.hit,v.intervalEvents.miss,v.intervalEvents.falseAlarm,v.intervalEvents.opposite,v.dailyEvents.falseAlarm]);
    const issues=a.holdoutIssues.map(d=>{const r=a.byIssue[d];return [d,r.n,fmt(r.continuous,2),fmt(r.legacy,2),fmt(r.hold,2)]});
    const sur=["short","medium","long"].map(k=>[k[0].toUpperCase()+k.slice(1),a.saturation[k].n,a.saturation[k].legacy,a.saturation[k].continuous]);
    $("validationBody").innerHTML='<p class="section-help">开发期截至 '+a.trainEnd+'，随后整期留出的 '+issues.length+' 期报告用于比较。下表按相同的品种和报告区间计算。变化幅度小于 '+a.eventBand+' 个百分点时视为持平。</p><div class="measure-strip" lang="en">'+measure("New MAE",fmt(c.mae,2)+" pp")+measure("Legacy MAE",fmt(l.mae,2)+" pp")+measure("Hold MAE",fmt(hold.mae,2)+" pp")+'</div>'+
      table(["Model","Markets × periods","MAE (pp)","Hits","Misses","False alarms","Opposite","1D false alarms"],rows,"wide-audit")+
      '<p class="chart-explanation">新版平均绝对误差较旧版变化 '+signed(c.mae-l.mae,2)+' 个百分点。区间漏报从 '+l.intervalEvents.miss+' 次变为 '+c.intervalEvents.miss+' 次，误报从 '+l.intervalEvents.falseAlarm+' 次变为 '+c.intervalEvents.falseAlarm+' 次。样本限于 23 个核心市场，不能外推到全部 33 个市场。</p><div class="audit-cols"><section><h3>MAE by held-out report</h3>'+
      table(["Report","N","New (pp)","Legacy","Hold"],issues)+'</section><section><h3>Extreme horizon scores · |score| ≥ 90</h3>'+table(["Horizon","Sessions × markets","Legacy","New"],sur)+'</section></div><div class="section-head"><h3>Forecast versus Kpler</h3><label class="mini-label">Instrument<select id="auditSymbol"><option value="">All markets</option></select></label></div><div id="auditRows"></div>';
    $("auditRows").parentElement.insertAdjacentHTML("afterbegin",weeklyComparison(weeklyTrial));
    if(later?.length){
      const title=document.createElement("h3");title.textContent="Subsequent reports";$("validationBody").append(title);
      const extra=document.createElement("div");extra.innerHTML='<p class="section-help">固定留出集之后新增的报告。代码从上一期仓位重算，要求前后截止日均有同市场收盘且区间完整。缺数据的记录保留空值。</p>'+table(["Report","Market","New %","Legacy %","Kpler %","Error pp"],later.map(r=>[r.issue,r.symbol,fmt(r.model),fmt(r.old),fmt(r.ref),r.model==null?"—":signed(r.model-r.ref)]));$("validationBody").append(extra);
    }
    const pick=$("auditSymbol");
    const weeklyByPair=new Map(weeklyTrial.map(r=>[r.symbol+"|"+r.issue,r]));
    Object.keys(a.bySymbol).sort().forEach(id=>pick.add(new Option(assets.get(id)?.name+" · "+id,id)));
    const records=()=>{
      const rs=a.holdoutRows.filter(r=>!pick.value||pick.value===r.symbol).slice().sort((x,y)=>y.issue.localeCompare(x.issue)||Math.abs(y.error)-Math.abs(x.error));
      $("auditRows").innerHTML=table(["Report","Market","Anchor %","New %","Weekly-adjusted %","Legacy %","Kpler %","New error pp","Adjusted error pp","Interval event (new)","1D event (new)"],rs.map(r=>{
        const w=weeklyByPair.get(r.symbol+"|"+r.issue);
        return [r.issue,r.symbol,fmt(r.anchor),fmt(r.predicted),fmt(w?.adjusted),fmt(r.legacy),fmt(r.reported),signed(r.error),w?signed(w.adjusted-r.reported):"—",event(r.predicted-r.anchor,r.reported-r.anchor,a.eventBand),event(r.dailyEstimate,r.dailyReported,a.eventBand)];
      }),"wide-audit");
    };pick.onchange=records;records();
  }
  function weekly(a,asof,weeklyData){
    const panel=$("weekCheck");
    const series=(weeklyData.assets[a.symbol]||[]).filter(x=>x.date<=asof&&x.available_from<=asof);
    if(!series.length){panel.innerHTML='<p class="empty-note">截至所选日期没有已可用的同市场官方周报。</p>';return}
    const byDay=new Map(a.history.map(r=>[r.date,r]));
    const joined=series.map((r,i)=>{
      const prior=series[i-1],gap=prior?(Date.parse(r.date)-Date.parse(prior.date))/86400000:0;
      const current=byDay.get(r.date)?.research?.raw,old=byDay.get(prior?.date)?.research?.raw;
      const comparable=prior&&gap>=4&&gap<=10;
      return {...r,flow:comparable?r.net-prior.net:null,model:comparable&&finite(current)&&finite(old)?current-old:null};
    });
    const last=joined.at(-1),lme=last.source==="lme",unit=lme?"delta-equivalent lots":"contracts";
    const name=lme?"LME · Investment Funds":"CFTC · Managed Money";
    panel.innerHTML='<p class="section-help" lang="en">'+name+' · '+a.name+' · '+unit+'</p><div class="measure-strip" lang="en">'+measure("Long",fmt(last.long,2))+measure("Short",fmt(last.short,2))+measure("Net",signed(last.net,2))+'</div><div class="cot-hover" tabindex="0" role="group" aria-label="Inspect weekly net positions"></div><output class="readout" lang="en"></output><p class="chart-insight"></p><p class="chart-source"></p>';
    const plot=panel.querySelector(".cot-hover"),tip=panel.querySelector("output"),cnOut=panel.querySelector(".chart-insight");
    const data=joined.slice(-16),n=data.length,W=500,L=65,R=484,T=23,B=106;
    const low=Math.min(0,...data.map(r=>r.net)),hi=Math.max(0,...data.map(r=>r.net));
    const x=i=>n===1?(L+R)/2:L+(R-L)*i/(n-1);
    const y=v=>B-(B-T)*(v-low)/(hi-low||1);
    const line=data.map((r,i)=>(i?"L":"M")+x(i).toFixed(1)+" "+y(r.net).toFixed(1)).join("");
    plot.innerHTML='<svg class="cot-svg" viewBox="0 0 500 131" role="img" aria-label="Weekly net fund position"><text x="65" y="12">Net fund position · '+unit+'</text><line x1="'+L+'" x2="'+R+'" y1="'+y(0)+'" y2="'+y(0)+'" stroke="#a4b5c3"/><text x="60" y="'+(T+4)+'" text-anchor="end">'+fmt(hi,0)+'</text><text x="60" y="'+(B+3)+'" text-anchor="end">'+fmt(low,0)+'</text><path d="'+line+'" fill="none" stroke="#8c445e" stroke-width="2.4"/><text x="'+L+'" y="125">'+data[0].date+'</text><text x="'+R+'" text-anchor="end" y="125">'+last.date+'</text><line class="cot-guide" y1="17" y2="108" stroke="#8098ac" stroke-dasharray="2 3"/><circle r="3.4" fill="#8c445e"/></svg>';
    let idx=n-1;
    const valid=joined.filter(r=>finite(r.model)&&finite(r.flow)&&r.model!==0&&r.flow!==0);
    const matches=valid.filter(r=>Math.sign(r.model)===Math.sign(r.flow)).length;
    const inspect=i=>{
      idx=Math.max(0,Math.min(n-1,i));const r=data[idx],g=plot.querySelector("line.cot-guide"),dot=plot.querySelector("circle");
      g.setAttribute("x1",x(idx));g.setAttribute("x2",x(idx));dot.setAttribute("cx",x(idx));dot.setAttribute("cy",y(r.net));
      tip.textContent=r.date+" · Long "+fmt(r.long,2)+" · Short "+fmt(r.short,2)+" · Net "+signed(r.net,2)+" · Weekly change "+signed(r.flow,2)+" · Price model "+signed(r.model,2)+" pp";
      const pair=finite(r.flow)&&finite(r.model);
      cnOut.textContent="统计日 "+r.date+"。"+(finite(r.flow)?"该类资金净持仓较上期"+(r.flow>0?"增加 ":r.flow<0?"减少 ":"持平 ")+fmt(Math.abs(r.flow),2)+(lme?" 手（Delta 等值）。":" 张合约。"):"缺少相邻可比周报。")+(pair?"同一报价市场模型同期变化 "+signed(r.model,2)+" 个百分点，"+(r.flow===0||r.model===0?"其中至少一项持平。":r.flow*r.model>0?"两者同向。":"两者反向。"):"本期缺少完整的同日配对，方向比较留空。");
      const src=panel.querySelector(".chart-source");src.replaceChildren();const a=document.createElement("a");a.href=r.url;a.textContent="官方周报";a.target="_blank";a.rel="noreferrer";src.append(a," · 本页可用日期 "+r.available_from+" · 截至所选日，非零可比周 "+matches+"/"+valid.length+" 同向。默认仓位只用周报核验方向；选择周报实验模式后，同市场基金净头寸占比的变化会进入估算。");
    };
    function point(e){const b=plot.getBoundingClientRect();inspect(Math.round(((e.clientX-b.left)*W/b.width-L)/(R-L)*(n-1)))}
    plot.onpointermove=point;plot.onpointerdown=point;
    plot.onkeydown=e=>{const keys={ArrowLeft:idx-1,ArrowRight:idx+1,Home:0,End:n-1};if(e.key in keys){e.preventDefault();inspect(keys[e.key])}};
    inspect(idx);
  }
  return {$,fmt,signed,tone,action,cn,en,table,weekly,renderAudit};
})();
