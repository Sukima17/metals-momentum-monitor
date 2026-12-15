function renderTradeChart(data,a,view){
  const $=id=>document.getElementById(id),plot=$("chartPlot"),output=$("chartReadout"),basis=$("chartBasis"),period=$("chartPeriod");
  const all=TradeLevels.bars(a);
  const p=TradeLevels.plan(a,data),plans=[p.primary].filter(Boolean);
  const q=TradeLevels.quote(a,data),f=n=>fmt(n,a.decimals),e=escapeHtml;
  $("chartQuote").textContent=a.name+" "+a.symbol+" · "+q.label+" "+f(q.value)+" "+(a.unit||"")+" · "+q.at+"（北京时间）";
  const hint=TradeLevels.openingNote(a,data);
  if(hint)$("chartQuote").textContent+=" ｜ "+hint;
  let pick=0,idx=null,shown=[];
  const replay=createFillReplay(data,a,draw);
  const bText=l=>l.kind+" · "+(l.side>0?"多":"空");
  function draw(){
    shown=all.slice(-Number(period.value));const l=plans[pick],pins=replay.layout(shown);
    basis.innerHTML=(plans.length>1?'<label>价位来源 <select id="chartSource">'+plans.map((v,i)=>'<option value="'+i+'" '+(pick===i?'selected':'')+'>'+e(bText(v))+'</option>').join("")+'</select></label>':"")+
      (l?'<b>'+e(bText(l))+'</b>　开仓价 '+f(l.entry)+'　收盘止损 '+f(l.stop)+'　参考目标一 '+f(l.targets[0])+'　参考目标二 '+f(l.targets[1])+'　'+e(l.note):e(p.label)+(p.note?' · '+e(p.note):'')+" · 无当前交易线");
    const source=$("chartSource");if(source)source.onchange=()=>{pick=Number(source.value);draw()};
    if(!shown.length){plot.textContent="暂无可核验的日线 OHLC，不能用收盘价模拟蜡烛。";output.textContent="";return}
    const W=Math.max(260,plot.clientWidth),H=W<520?250:310,left=8,right=W<520?57:76,bottom=H-25,top=16,edge=W-right;
    const levels=l?[["开仓价",l.entry,"#2576b8"],["止损",l.stop,"#b26b13"],["目标一",l.targets[0],"#257a70"],["目标二",l.targets[1],"#257a70"]].filter(x=>x[1]>0):[];
    const prices=[...shown.flatMap(b=>[b.high,b.low]),...levels.map(x=>x[1]),...pins.map(g=>g.price)],lo=Math.min(...prices),hi=Math.max(...prices),pad=(hi-lo)*.06||a.tick||1;
    const y=v=>top+(hi+pad-v)/(hi-lo+2*pad)*(bottom-top);
    const step=(edge-left)/shown.length,x=i=>left+(i+.5)*step,bw=Math.max(1,Math.min(12,step*.66));
    const line=(x1,y1,x2,y2,attr)=>'<line x1="'+x1+'" x2="'+x2+'" y1="'+y1+'" y2="'+y2+'" '+attr+'/>';
    const text=(x,y,label,attr="")=>'<text x="'+x+'" y="'+y+'" '+attr+'>'+e(label)+'</text>';
    let g="";
    for(let i=0;i<=4;i++){const v=lo+(hi-lo)*i/4,yy=y(v);g+=line(left,yy,edge,yy,'stroke="#dce9f1"')+text(edge+3,yy+4,f(v))}
    for(let i=0;i<shown.length;i++){
      const b=shown[i],cx=x(i),up=b.close>=b.open,col=up?"#c3444d":"#168766",rectY=Math.min(y(b.open),y(b.close));
      g+=line(cx,y(b.high),cx,y(b.low),'stroke="'+col+'"')+'<rect x="'+(cx-bw/2)+'" y="'+rectY+'" width="'+bw+'" height="'+Math.max(1.5,Math.abs(y(b.open)-y(b.close)))+'" fill="'+col+'"/>';
      if(b.tag!=="已确认")g+='<rect x="'+(cx-step/2)+'" y="'+(top-4)+'" width="'+step+'" height="'+(bottom-top+4)+'" fill="none" stroke="#397eab" stroke-dasharray="3 2"/>';
    }
    const keys=["E","S","T1","T2"],legend={"开仓价":"E","收盘参考":"E","止损":"S","目标一":"T1","目标二":"T2"};
    for(const [label,val,c] of levels){
      const n=keys.indexOf(legend[label]),sx=edge-Math.min(82,(edge-left)*.3);
      g+=line(sx,y(val),edge,y(val),'stroke="'+c+'" stroke-width="1.6" stroke-dasharray="4 2" aria-label="'+e(label)+" "+f(val)+'"');
      g+=text(sx+14*n,Math.max(12,y(val)-2),legend[label],'style="fill:'+c+';font-weight:700;paint-order:stroke;stroke:white;stroke-width:2px"');
    }
    g+=text(left,H-4,shown[0].date)+text(edge,H-4,shown.at(-1).date,'text-anchor="end"')+line(0,top,0,bottom,'id="candleCursor" stroke="#617e94" stroke-dasharray="2 3"');
    g+=pins.map(pin=>replay.markup(pin,x(pin.i),y(pin.price))).join("");
    plot.innerHTML='<svg viewBox="0 0 '+W+' '+H+'" role="img" aria-label="'+e(a.name)+'日K，按左右方向键查看逐日价格">'+g+'</svg>';
    function inspect(i){idx=Math.max(0,Math.min(shown.length-1,i));const b=shown[idx],cursor=$("candleCursor");cursor.setAttribute("x1",x(idx));cursor.setAttribute("x2",x(idx));
      output.textContent=[b.date+" · "+b.tag+(b.tag!=="已确认"&&b.as_of?" · 数据时刻 "+b.as_of:""),"开 "+f(b.open),"高 "+f(b.high),"低 "+f(b.low),"收 "+f(b.close),a.unit].join("　")}
    const pointer=ev=>{const rect=plot.getBoundingClientRect();inspect(Math.floor(((ev.clientX-rect.left)*W/rect.width-left)/step))};
    plot.onpointermove=ev=>{if(ev.pointerType==="mouse")pointer(ev)};
    plot.onpointerdown=ev=>{const b=plot.querySelector("svg").getBoundingClientRect();
      const px=(ev.clientX-b.left)*W/b.width,py=(ev.clientY-b.top)*H/b.height;
      if(!replay.hit(px,py,x,y))pointer(ev);
    };
    const pinnedDay=replay.connect(date=>{const i=shown.findIndex(b=>b.date===date);if(i>=0)inspect(i)});
    plot.onkeydown=ev=>{if(ev.key==="Enter"&&shown[idx]){ev.preventDefault();replay.onDay(shown[idx].date);return}if(["ArrowLeft","ArrowRight","Home","End"].includes(ev.key)){ev.preventDefault();inspect(ev.key==="Home"?0:ev.key==="End"?shown.length-1:idx+(ev.key==="ArrowRight"?1:-1))}};
    const pinnedIndex=pinnedDay?shown.findIndex(b=>b.date===pinnedDay):-1;
    inspect(pinnedIndex>=0?pinnedIndex:(idx??shown.length-1))
  }
  period.onchange=()=>{idx=null;draw()};replay.load();
  if(typeof ResizeObserver!=="undefined"){
    let prev=plot.clientWidth;const ro=new ResizeObserver(()=>{if(plot.clientWidth!==prev){prev=plot.clientWidth;draw()}});ro.observe(plot);
  }
}
