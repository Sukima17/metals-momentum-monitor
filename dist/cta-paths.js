/* Replay the close-only state from cta_preview.py without reading any future close. */
const CtaPaths=(()=>{
  "use strict";
  const targets=[5,2,0,-2,-5], colors=["#b62743","#d05728","#526e89","#008775","#006049"];
  const specs=[[8,32,20],[16,64,60],[32,128,120]].map(([f,s,n])=>{
    const a=1-2/(f+1), b=1-2/(s+1);
    return {f,s,n,scale:Math.sqrt(a*a/(1-a*a)+b*b/(1-b*b)-2*a*b/(1-a*b))};
  });
  function advance(st,close){
    const logs=st.logs, ema=st.ema,p=Math.log(close),len=logs.length;
    if(!Number.isFinite(p))throw Error("Invalid close");
    let squares=0;
    for(let i=len-20;i<len&&i>0;i++)squares+=(logs[i]-logs[i-1])**2;
    const vol=Math.max(1e-6,Math.sqrt(squares/20));
    let raw=0;
    // The 32-session EMA belongs to two pairs but advances only once.
    for(const k of [8,16,32,64,128])ema[k]=ema[k]==null?p:ema[k]+2/(k+1)*(p-ema[k]);
    for(const {f,s,n,scale} of specs){
      if(len>=127){
        const z=(ema[f]-ema[s])/(vol*scale), t=(p-logs[len-n])/(vol*Math.sqrt(n));
        raw+=50*(z/Math.hypot(1,z)+t/Math.hypot(1,t));
      }
    }
    logs.push(p);if(logs.length>128)logs.shift();
    return len>=127?raw/3:null;
  }
  const copy=s=>({ema:{...s.ema},logs:s.logs.slice()});
  function project(asset,row,book,audit,mode,n,shape){
    const m=row?.research;
    if(!m||!book.start||!(book.tick>0))return null;
    const st=copy(book.start);
    let actual=null;
    for(const r of asset.history){
      if(r.date>row.date)break;
      actual=advance(st,r.close);
    }
    // Recheck against the published raw score before calculating scenarios.
    if(!Number.isFinite(actual)||Math.abs(actual-m.raw)>.00051)return null;
    const anchored=mode!=="raw"&&m.anchor,weekly=mode==="weekly"&&m.w;
    const base=anchored?m.baseOffset+(weekly?weekly.offset:0):0;
    const gain=anchored&&row.date>=audit.trainEnd?audit.gain:1;
    const net=v=>Math.max(-100,Math.min(100,base+gain*v));
    const current=mode==="raw"?m.raw:weekly?weekly.p:m.p;
    if(!Number.isFinite(base)||Math.abs(net(actual)-current)>.00051)return null;
    return targets.map(target=>{
      const state=copy(st);
      return Array.from({length:n},(_,i)=>{
        const t=i+1, move=shape==="first"?1:shape==="last"?Number(t===n):t/n;
        const ideal=row.close*(1+target/100)**move;
        const ticks=ideal/book.tick, whole=Math.floor(ticks);
        const nearest=ticks-whole===.5 && whole%2===0?whole:Math.round(ticks);
        const close=target===0||move===0?row.close:+(nearest*book.tick).toFixed(8);
        return {close,p:net(advance(state,close))};
      });
    });
  }
  const name=p=>p===0?"Flat":(p>0?"+":"")+p+"%";
  const line=(x,y,X,Y,c,attr="")=>'<line x1="'+x+'" y1="'+y+'" x2="'+X+'" y2="'+Y+'" stroke="'+c+'" '+attr+'/>';
  const text=(x,y,anchor,s,c="#50708d")=>'<text x="'+x+'" y="'+y+'" text-anchor="'+anchor+'" fill="'+c+'">'+s+'</text>';
  let redraw=()=>{},observer;
  function chart(item,n,model){
    const {$,fmt,signed}=CtaResearch;
    const {asset:a,row,paths,now}=item,host=$("pathPlot");
    const hist=a.history.filter(r=>r.date<=row.date).slice(-n-1).map(r=>({date:r.date,p:model(r).p,close:r.close,ok:r.change!=null}));
    while(hist.length>1&&!Number.isFinite(hist[0].p))hist.shift();
    const h=hist.length-1, w=Math.max(230,host.clientWidth),H=288,left=42,right=w-51,T=23,B=H-33;
    const X0=left+(right-left)*(h ? .405 : 0);
    const xs=t=>t<0?X0+(X0-left)*t/h:X0+(right-X0)*t/n;
    const values=hist.concat(paths.flat()).map(x=>x.p).filter(Number.isFinite);
    const low=Math.min(...values),high=Math.max(...values),range=high-low;
    const step=range<=18?5:range<=42?10:range<=80?20:range<=122?25:50;
    let min=Math.max(-100,Math.floor((low-1)/step)*step),max=Math.min(100,Math.ceil((high+1)/step)*step);
    if(max-min<step*3){max=Math.min(100,min+step*3);min=max-step*3}
    const ys=y=>B-(B-T)*(y-min)/(max-min);
    const ink="#143f65";
    let s='<svg width="'+w+'" height="'+H+'" role="img" aria-label="Estimated net position in percent by session"><rect x="'+X0+'" y="'+(T-9)+'" width="'+(right-X0)+'" height="'+(B-T+14)+'" fill="#e5f2ff"/>';
    for(let y=min;y<=max;y+=step)s+=line(left,ys(y),right,ys(y),y===0?"#7498b4":"#c7deef")+text(left-6,ys(y)+4,"end",y);
    if(h)s+=text(left,H-9,"start",hist[0].date.slice(5));
    s+=line(X0,T-8,X0,B+6,"#7498b4",'stroke-dasharray="4 3"')+text(X0,H-9,"middle","Now",ink)+text(right,H-9,"middle","T+"+n);
    for(let i=1;i<=h;i++){
      const v=hist[i],prev=hist[i-1];
      if(v.ok&&Number.isFinite(prev.p)&&Number.isFinite(v.p))s+=line(xs(i-1-h),ys(prev.p),xs(i-h),ys(v.p),ink,'stroke-width="2.6"');
    }
    const ends=[];
    paths.forEach((path,k)=>{
      const pts=[{p:now.p},...path].map((v,i)=>xs(i)+","+ys(v.p)).join(" ");
      s+='<polyline points="'+pts+'" stroke="'+colors[k]+'" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" fill="none" stroke-dasharray="'+["none","6 4","2 4","6 4","none"][k]+'"/>';
      ends.push({k,y:ys(path.at(-1).p)});
    });
    ends.sort((a,b)=>a.y-b.y||a.k-b.k);
    for(let i=0;i<5;i++)ends[i].pos=Math.max(ends[i].y,i?ends[i-1].pos+17:T);
    for(let i=4;i>=0;i--){
      const e=ends[i];e.pos=Math.min(e.pos,i===4?B:ends[i+1].pos-17);
      s+=line(right,e.y,right+9,e.pos,colors[e.k])+text(right+12,e.pos+4,"start",name(targets[e.k]),colors[e.k]);
    }
    host.innerHTML=s+'<circle cx="'+X0+'" cy="'+ys(now.p)+'" r="4" fill="'+ink+'"/><g class="lab-cross"></g></svg>';
    let index=n;
    function inspect(t){
      index=Math.min(n,Math.max(-h,t));
      const x=xs(index),vs=index<=0?[hist[h+index]]:paths.map(p=>p[index-1]);
      host.querySelector(".lab-cross").innerHTML=line(x,T-8,x,B+5,"#7794ae",'stroke-dasharray="2 3"')+vs.map((v,i)=>Number.isFinite(v.p)?'<circle cx="'+x+'" cy="'+ys(v.p)+'" r="3.6" fill="'+(index<=0?ink:colors[i])+'"/>':"").join("");
      $("pathReadout").innerHTML=index<=0?vs[0].date+" · Close "+fmt(vs[0].close,5)+" "+a.unit+" · Net "+signed(vs[0].p,2)+"%":"<b>T+"+index+"</b>　"+vs.map((v,i)=>'<span style="color:'+colors[i]+'">'+name(targets[i])+' <b>'+signed(v.p,2)+'%</b></span>').join("　");
    }
    function point(e){
      const x=e.clientX-host.getBoundingClientRect().left;
      let j=0;
      for(let t=-h;t<=n;t++)if(Math.abs(xs(t)-x)<Math.abs(xs(j)-x))j=t;
      inspect(j);
    }
    host.onpointermove=host.onpointerdown=point;
    host.onpointerleave=e=>{if(e.pointerType==="mouse")inspect(n)};
    host.onkeydown=e=>{
      const j={Home:-h,End:n,ArrowLeft:index-1,ArrowRight:index+1}[e.key];
      if(j!=null){e.preventDefault();inspect(j)}
    };
    inspect(n);
  }
  function draw(markets,selected,atDate,model,day,mode,research,pick){
    const {$,fmt,signed,table,action,en,cn}=CtaResearch;
    const n=+$("pathN").value,shape=$("pathShape").value,sort=$("pathSort").value;
    const all=markets.map(asset=>{
      const row=atDate(asset),now=model(row);
      const paths=project(asset,row,research.assets[asset.symbol],research.audit,mode,n,shape);
      if(!paths)return null;
      const end=paths.map(path=>path.at(-1).p),flat=end[2];
      return {asset,row,now,paths,end,flat,up:end[1]-flat,down:end[3]-flat,drift:flat-now.p};
    }).filter(Boolean);
    const active=all.find(i=>i.asset===selected)||all[0],market=$("pathMarket");
    market.replaceChildren(...all.map(({asset:a})=>new Option(a.name+" · "+a.exchange+" · "+a.symbol,a.symbol)));
    market.disabled=!active;market.onchange=()=>pick(market.value);
    for(const id of ["pathShape","pathN","pathSort"])$(id).onchange=()=>pick(market.value);
    $("deskCount").textContent=all.length+" / "+markets.length+" markets";
    $("pathBody").hidden=!active;$("pathMissing").hidden=!!active;
    if(!active){
      redraw=()=>{};$("pathMeta").textContent="";
      $("pathMissing").textContent="当前筛选下没有可复算的仓位。请检查日期、品种范围或行情数据完整性。";return;
    }
    const {row,asset:a,now,paths,end,flat,drift}=active;
    market.value=a.symbol;
    $("pathMeta").textContent=row.date+"  ·  "+now.basis+(now.anchor?"  ·  Report "+now.anchor:"")+(now.week?"  ·  Week "+now.week:"");
    $("pathTitle").innerHTML='<h3>Net position (%)</h3><b>'+signed(now.p,2)+'%  ·  '+fmt(row.close,5)+' '+a.unit+'</b>';
    $("pathTableTitle").textContent="T+"+n+"  ·  Scenario outcomes";
    $("pathTable").innerHTML=table(["Move","Close","Net %","Δ now<br>pp","Δ flat<br>pp","Action"],paths.map((p,i)=>[
      '<b style="color:'+colors[i]+'">'+name(targets[i])+'</b>',fmt(p.at(-1).close,5),signed(end[i],2),signed(end[i]-now.p,2),signed(end[i]-flat,2),en[action(now.p,end[i])]
    ]),"lab-table");
    $("pathInsight").textContent="未来 "+n+" 个交易日若持平，模型仓位变化 "+signed(drift,2)+" 个百分点。若累计上涨约 2%，模型"+cn[action(now.p,end[1])]+"，期末净仓位 "+signed(end[1],2)+"%。若累计下跌约 2%，模型"+cn[action(now.p,end[3])]+"，期末净仓位 "+signed(end[3],2)+"%。"+(Math.abs(now.p)===100?" 当前已达模型限幅，净仓位不变时，原始信号仍可能变化。":"");
    $("pathBasis").textContent=" 价格按报价步长取整，路径可选逐日等比、首日到位或末日到位。"+(now.anchor?"固定当前报告起点。":"当前使用纯价格模型。")+(now.week?"周报调整保持不变。":mode==="weekly"?"缺少可配对周报，沿用基准。":"")+"情景沿用现有连续报价，不推测新报告或未来资金流。";
    redraw=()=>chart(active,n,model);redraw();
    if(!observer){observer=new ResizeObserver(()=>{if($("pathPlot").clientWidth)redraw()});observer.observe($("pathPlot"))}
    if(sort!=="market")all.sort((a,b)=>Math.abs(b[sort])-Math.abs(a[sort]));
    $("pathGrid").innerHTML=table(["Market","Close date","Now %","−5%","−2%","Flat","+2%","+5%","Flat drift<br>pp","Up 2% vs flat<br>pp","Down 2% vs flat<br>pp"],
      all.map(o=>['<button class="table-link" data-path="'+o.asset.symbol+'">'+o.asset.name+' · '+o.asset.exchange+'</button>',o.row.date,signed(o.now.p,2),...o.end.slice().reverse().map(x=>signed(x,2)),...[o.drift,o.up,o.down].map(x=>'<b class="'+CtaResearch.tone(x)+'">'+signed(x,2)+'</b>')]),"lab-table lab-wide");
    for(const b of $("pathGrid").querySelectorAll("button")){
      b.closest("tr").classList.toggle("lab-chosen",b.dataset.path===a.symbol);
      b.onclick=()=>{pick(b.dataset.path);$("projections").scrollIntoView({block:"start"})};
    }
  }
  return {draw,project};
})();
if(typeof module!=="undefined")module.exports=CtaPaths;
