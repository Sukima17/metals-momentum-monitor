/* Daily variety-wide open interest. Never use main-contract OI as a substitute. */
const StyleInterest=(()=>{
  const groups=[
    ["Base metals",["CU0","AL0","ZN0","PB0","NI0","SN0","LC0"]],
    ["Precious metals",["AU0","AG0"]],
    ["Steel & iron ore",["RB0","HC0","SS0","I0"]],
    ["Coal & alloys",["J0","JM0","SF0","SM0"]]
  ];
  const names={CU0:"Copper",AL0:"Aluminium",ZN0:"Zinc",PB0:"Lead",NI0:"Nickel",SN0:"Tin",AU0:"Gold",AG0:"Silver",LC0:"Lithium carbonate",RB0:"Steel rebar",HC0:"Hot-rolled coil",SS0:"Stainless steel",I0:"Iron ore",J0:"Coke",JM0:"Coking coal",SF0:"Ferrosilicon",SM0:"Silicomanganese"};
  const fmt=(x,n=0)=>Number.isFinite(x)?x.toLocaleString("en-US",{maximumFractionDigits:n,minimumFractionDigits:n}):"—";
  const signed=(x,n=0)=>(x>0?"+":"")+fmt(x,n);
  function startOf(day,months){
    const t=new Date(day+"T00:00:00Z"),date=t.getUTCDate();
    t.setUTCDate(1);t.setUTCMonth(t.getUTCMonth()-months);
    t.setUTCDate(Math.min(date,new Date(Date.UTC(t.getUTCFullYear(),t.getUTCMonth()+1,0)).getUTCDate()));
    return t.toISOString().slice(0,10);
  }
  function stats(series,day,months,calendar){
    const start=startOf(day,months);
    const rows=series.filter(([d,v])=>d>=start&&d<=day&&Number.isFinite(v)&&v>=0);
    if(rows.at(-1)?.[0]!==day||rows.length<2)return null;
    const days=calendar.filter(d=>d>=start&&d<=day),order=new Map(days.map((d,i)=>[d,i]));
    const n=rows.length,current=rows.at(-1)[1],vs=rows.map(r=>r[1]);
    const avg=vs.reduce((a,b)=>a+b,0)/n;
    const sd=Math.sqrt(vs.reduce((a,b)=>a+(b-avg)**2,0)/(n-1));
    const z=sd?(current-avg)/sd:null;
    const pct=100*vs.filter(v=>v<=current).length/n;
    const delta=lag=>{
      const v=rows.find(r=>r[0]===days.at(-1-lag));
      return v?current-v[1]:null;
    };
    const min=Math.min(...vs),max=Math.max(...vs);
    const size=Math.max(1,Math.ceil((max-min+1)/Math.min(30,Math.ceil(Math.sqrt(n)*1.7))));
    const bins=Array.from({length:1+Math.floor((max-min)/size)},(_,i)=>({lo:min+i*size,hi:min+(i+1)*size-1,days:[]}));
    for(const [d,v] of rows)bins[Math.floor((v-min)/size)].days.push(d);
    return {rows,days,order,current,n,avg,z,pct,min,max,sd,bins,size,one:delta(1),five:delta(5)};
  }
  const line=(x,y,X,Y,color,attrs="")=>'<line x1="'+x+'" x2="'+X+'" y1="'+y+'" y2="'+Y+'" stroke="'+color+'" '+attrs+'/>';
  const text=(x,y,v,a="middle")=>'<text x="'+x+'" y="'+y+'" fill="#537088" text-anchor="'+a+'">'+v+'</text>';
  function plot(card,s,history,normal){
    const host=card.querySelector(".oi-plot"),out=card.querySelector("output");
    const w=host.clientWidth,H=188,L=44,R=w-15,T=21,B=H-26,W=R-L;
    if(W<80)return;
    let content='<svg width="'+w+'" height="'+H+'" role="img" aria-label="'+(history?"Open interest by date":"Frequency by open interest interval")+'">';
    let locations=[],summaries=[],index;
    const compact=n=>n>=1e6?fmt(n/1e6,2)+"m":n>=1000?fmt(n/1000,n<1e5?1:0)+"k":fmt(n);
    const guide=(y,n)=>line(L,y,R,y,"#dbe8f4")+text(L-6,y+4,n,"end");
    if(history){
      const pad=Math.max(1,(s.max-s.min)*.07),low=Math.max(0,s.min-pad),hi=s.max+pad;
      const x=d=>L+(W-3)*s.order.get(d)/(s.days.length-1),y=v=>B-(B-T)*(v-low)/(hi-low);
      for(const f of [0,.5,1]){const v=low+f*(hi-low);content+=guide(y(v),compact(v))}
      content+=text(L,T-8,"Lots","start")+line(L,y(s.avg),R,y(s.avg),"#8cabc2",'stroke-dasharray="3 4"');
      let d="";
      s.rows.forEach(([day,v],i)=>{
        const joined=i&&s.order.get(day)===s.order.get(s.rows[i-1][0])+1;
        d+=(joined?"L":"M")+x(day)+","+y(v);
        locations.push([x(day),y(v)]);
        summaries.push(day+"   ·   "+fmt(v)+" lots");
      });
      content+='<path d="'+d+'" stroke="#106eaf" stroke-width="2" fill="none"/>';
      content+=text(L,H-5,s.days[0],"start")+text(R,H-5,s.days.at(-1),"end");
      index=s.rows.length-1;
    }else{
      const {bins,size,min,current,avg,sd,n}=s,bw=W/bins.length;
      const x=v=>L+W*(v-min)/(bins.length*size);
      const density=v=>sd?n*size*Math.exp(-.5*((v-avg)/sd)**2)/(sd*Math.sqrt(2*Math.PI)):0;
      const ymax=Math.ceil(Math.max(normal?density(avg):0,...bins.map(b=>b.days.length))/2)*2;
      const y=v=>B-(B-T)*v/ymax;
      for(const count of [0,ymax/2,ymax])content+=guide(y(count),count);
      content+=text(L,T-8,"Sessions","start");
      index=Math.floor((current-min)/size);
      bins.forEach((b,i)=>{
        const xx=L+i*bw,yy=y(b.days.length);
        content+='<rect x="'+(xx+1)+'" y="'+yy+'" width="'+Math.max(1,bw-2)+'" height="'+(B-yy)+'" rx="1.2" fill="'+(i===index?"#167bc5":"#a2c8e9")+'"/>';
        locations.push([xx+bw/2,yy]);
        summaries.push(fmt(b.lo)+" – "+fmt(b.hi)+" lots  ·  "+b.days.length+" / "+n+" sessions"+(b.days.length?"  ·  Last "+b.days.at(-1):""));
      });
      if(normal&&sd){
        let d="";
        for(let i=0;i<=160;i++){
          const v=min+bins.length*size*i/160;
          d+=(i?"L":"M")+x(v)+","+y(density(v));
        }
        content+='<path d="'+d+'" fill="none" stroke="#365bbb" stroke-width="1.9"/>';
      }
      const today=x(current);
      content+=line(today,T-1,today,B,"#c23d43",'stroke-width="1.8" stroke-dasharray="5 3"');
      content+=text(R,13,"Current "+fmt(current),"end");
      const ticks=W<310?2:4;
      for(let i=0;i<=ticks;i++)content+=text(L+W*i/ticks,H-5,compact(min+bins.length*size*i/ticks),i===0?"start":i===ticks?"end":"middle");
    }
    host.innerHTML=content+'<g class="oi-cursor"></g></svg>';
    const last=index;
    function inspect(i){
      index=Math.min(locations.length-1,Math.max(0,i));
      const [x,y]=locations[index];
      host.querySelector(".oi-cursor").innerHTML=line(x,T,x,B,"#477694",'stroke-dasharray="2 3"')+'<circle cx="'+x+'" cy="'+y+'" r="3.5" fill="#154c78"/>';
      out.textContent=summaries[index];
    }
    function point(e){
      const x=e.clientX-host.getBoundingClientRect().left;
      let best=0;
      locations.forEach(([v],i)=>{if(Math.abs(v-x)<Math.abs(locations[best][0]-x))best=i});
      inspect(best);
    }
    host.onpointermove=host.onpointerdown=point;
    host.onpointerleave=e=>{if(e.pointerType==="mouse")inspect(last)};
    host.onkeydown=e=>{
      const i={Home:0,End:locations.length-1,ArrowRight:index+1,ArrowLeft:index-1}[e.key];
      if(i!=null){e.preventDefault();inspect(i)}
    };
    inspect(last);
  }
  function init(){
    const $=id=>document.getElementById(id);
    const F=window.StyleFactors,grid=$("oiGrid"),group=$("oiGroup"),windowSize=$("oiWindow"),view=$("oiView"),date=$("smDate");
    if(!grid||!F)return;
    const data=window.styleOpenInterest?.assets||{};
    const calendar=[...new Set(Object.values(data).flatMap(a=>(a.rows||[]).map(r=>r[0])))].sort();
    const all=groups.flatMap(g=>g[1]);
    groups.forEach(([g],i)=>group.add(new Option(g,i)));
    group.add(new Option("All markets",groups.length));
    const selected=F.find(date.value,$("stageAsset").value)?.symbol;
    if(selected&&F.params.has("id"))group.value=String(Math.max(0,groups.findIndex(g=>g[1].includes(selected))));
    if([...group.options].some(o=>o.value===F.params.get("oiGroup")))group.value=F.params.get("oiGroup");
    if(["3","6","12"].includes(F.params.get("oiWindow")))windowSize.value=F.params.get("oiWindow");
    if(F.params.get("oiView")==="line")view.value="line";
    const normal=$("oiNormal");
    let charts=[];
    const observer=new ResizeObserver(entries=>{for(const e of entries){const draw=charts.find(c=>c.host===e.target)?.draw;if(draw)draw()}});
    function render(){
      observer.disconnect();charts=[];grid.replaceChildren();
      const day=date.value,months=+windowSize.value,symbols=groups[+group.value]?.[1]||all;
      const history=view.value==="line";
      normal.parentElement.hidden=history;
      const metrics=new Map(all.map(sym=>[sym,stats(data[sym]?.rows||[],day,months,calendar)]));
      const count=all.filter(k=>metrics.get(k)).length;
      const partial=all.filter(k=>{const s=metrics.get(k);return s&&s.n<s.days.length}).length;
      $("oiCoverage").textContent=day+"　当日可比 "+count+" / "+all.length+" 个品种。"+(partial?partial+" 个品种的窗口有缺数。":"")+(history?"蓝线为每日总持仓，虚线为区间均值。":"红色虚线为当前值，深蓝柱为所在区间。"+(normal.checked?"蓝色曲线为同均值和标准差的正态参考。":""));
      $("oiSource").textContent="数据来自东方财富品种加权日线、上期所分月日表或新浪分月行情，按卡片标注。窗口起止日均计入，缺失日不补值。总持仓不参与风格打分和 CTA 仓位计算。";
      for(const symbol of symbols){
        const s=metrics.get(symbol),a=data[symbol],card=document.createElement("article");
        const market=F.rows(day).find(r=>r.symbol===symbol);
        card.className="oi-card";grid.append(card);
        const latest=a?.rows?.findLast(r=>r[0]<=day);
        const title='<h3>'+names[symbol]+' <small>'+symbol+'</small></h3>';
        if(!s){
          card.innerHTML=title+'<p class="sb-foot">'+(latest?"数据截至 "+latest[0]+"，所选日无完整可比值。":"暂无所选日期的可比总持仓。")+'</p>';continue;
        }
        const tag=s.pct>=95?"high":s.pct<=5?"low":"normal";
        const stat=(label,value)=>'<div><small>'+label+'</small><b>'+value+'</b></div>';
        const dayChange=s.one===null?"—":signed(s.one)+(s.current-s.one>0?" ("+signed(100*s.one/(s.current-s.one),2)+"%)":"");
        const daily=s.one==null?"":s.one>0?"rise":s.one<0?"fall":"";
        const fallback=a.shfeThrough?"SHFE · All months":a.sinaThrough?"Sina · Monthly contracts":null;
        const cutoff=a.shfeThrough||a.sinaThrough;
        let source=fallback&&s.rows[0][0]<=cutoff?(day<=cutoff?fallback:fallback+" through "+cutoff+" / Eastmoney"):"Eastmoney · "+a.code;
        const monthly=(a.monthlyDays||[]).filter(d=>d>=s.rows[0][0]&&d<=day);
        if(monthly.length)source+=" + Sina ("+monthly.length+" days)";
        card.innerHTML='<header lang="en"><div>'+title+'<span class="oi-tag '+tag+'">Percentile '+fmt(s.pct,1)+'%</span></div><div class="oi-level"><strong>'+fmt(s.current)+'</strong> lots<small class="'+daily+'">1D '+dayChange+'</small></div></header>'+
          '<div class="oi-plot" tabindex="0" role="group" aria-label="'+names[symbol]+' open interest. Use arrow keys for observations."></div><output lang="en"></output>'+
          '<div class="oi-stats" lang="en">'+stat("Mean",fmt(s.avg))+stat("Z-score",signed(s.z,2))+stat("1D · lots",signed(s.one))+stat("5D · lots",signed(s.five))+'</div>'+
          '<div class="oi-caption" lang="en">'+source+'　·　'+s.rows[0][0]+' – '+day+'　·　'+s.n+' sessions</div>';
        const note=document.createElement("p");note.className="oi-note";
        const position=s.pct>=95?"处于样本最高约 5% 区域":s.pct<=5?"处于样本最低约 5% 区域":"位于样本第 "+fmt(s.pct,1)+" 百分位";
        note.textContent=(market?.name||names[symbol])+"总持仓"+position+(s.one==null?"，前一交易日缺数。":s.one===0?"，当日持平。":"，当日"+(s.one>0?"增加 ":"减少 ")+fmt(Math.abs(s.one))+" 手。")+(s.n<s.days.length?"共有 "+(s.days.length-s.n)+" 个交易日未取得可比总量，分位仅按有效样本计算。":"");
        if(monthly.includes(day))note.textContent+=" 当日采用已核齐的分月合计，口径与加权日线可能有差异。";
        card.append(note);
        const host=card.querySelector(".oi-plot"),draw=()=>plot(card,s,history,normal.checked);
        charts.push({host,draw});draw();observer.observe(host);
      }
    }
    for(const field of [group,windowSize,view,date,normal])field.addEventListener("change",render);
    for(const field of [group,windowSize,view])field.addEventListener("change",()=>{
      const dest=new URL(location.href);
      dest.searchParams.set(field.id,field.value);
      history.replaceState(null,"",dest);
    });
    render();
  }
  return {init,stats,startOf};
})();
if(typeof module!=="undefined")module.exports=StyleInterest;
if(typeof document!=="undefined")StyleInterest.init();
