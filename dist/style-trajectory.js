(() => {
  const F=window.StyleFactors, get=id=>document.getElementById(id);
  if(!F){get('trRead').textContent='风格收盘快照暂缺。';get('trSlider').hidden=true;return;}
  const day=get('trDate'), period=get('trWindow'), root=get('trPlot'), slider=get('trIndex');
  F.controls(day);
  let asset=F.params.get('id');
  const namespace='http://www.w3.org/2000/svg';
  function svg(parent,tag,attrs,label){
    const n=document.createElementNS(namespace,tag);
    for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);
    if(label!=null)n.textContent=label;parent.append(n);return n;
  }
  function draw(){
    if(!asset)return;
    root.replaceChildren();
    const end=F.dates.indexOf(day.value), dir=1, n=Number(period.value);
    const dates=F.dates.slice(Math.max(0,end-n+1),end+1);
    const points=dates.map((d,i)=>{
      const r=F.find(d,asset), [,x,y]=F.values(r,dir);
      return {d,i,r,x,y,valid:Number.isFinite(x)&&Number.isFinite(y)};
    });
    const valid=points.filter(p=>p.valid), name=points.find(p=>p.r)?.r.name || '';
    const scope=name+' · 固定口径';
    const back=get('trBack');back.href=F.url('style-switching.html',day.value,dir,asset,'card-'+asset);
    get('trNote').textContent=dates[0]+' 至 '+day.value+' · '+valid.length+'/'+points.length+' 次收盘有坐标。数据来自 CTA 风格收盘快照，缺数处断线。';
    get('trSlider').hidden=!valid.length;
    if(!valid.length){
      root.append(F.el('p','sb-empty','所选窗口缺少成对的估值与趋势读数。'));
      get('trRead').textContent=name?scope+' · '+(!points.some(p=>Number.isFinite(p.x))?'缺少五年价格锚。':'缺少连续可用的指标。'):'该品种尚未纳入三风格研究。';
      return;
    }
    const width=Math.max(260,Math.floor(root.clientWidth)), height=260;
    const l=40,r=width-12,t=24,b=height-39;
    const step=Math.max(...valid.map(p=>Math.abs(p.x)))>80?40:20;
    const lo=Math.floor(Math.min(-20,...valid.map(p=>p.x))/step)*step-4;
    const hi=Math.ceil(Math.max(20,...valid.map(p=>p.x))/step)*step+4;
    const X=x=>l+(r-l)*(x-lo)/(hi-lo),Y=y=>b-(y+9)/18*(b-t);
    const graph=svg(root,'svg',{viewBox:'0 0 '+width+' '+height,role:'img','aria-label':scope+' 估值与趋势的逐日轨迹'});
    const line=(x1,y1,x2,y2,attrs)=>svg(graph,'line',{x1,y1,x2,y2,...attrs});
    const txt=(x,y,label,anchor='start')=>svg(graph,'text',{x,y,'text-anchor':anchor,fill:'#385d7a','font-size':11},label);
    const xCut=F.factors[1].cut,yCut=F.factors[2].cut;
    svg(graph,'rect',{x:l,y:t,width:r-l,height:b-t,fill:'#f1f6fb'});
    for(const v of [...new Set([-xCut,xCut,...Array.from({length:Math.floor((hi-lo-8)/step)+1},(_,i)=>lo+4+i*step)])]){
      line(X(v),t,X(v),b,{stroke:Math.abs(v)===xCut?'#557890':'#cfdee9','stroke-dasharray':Math.abs(v)===xCut?'5 3':'2 5'});
      txt(X(v),b+15,F.fmt(v),'middle');
    }
    for(const v of [-8,-4,0,4,8]){
      line(l,Y(v),r,Y(v),{stroke:Math.abs(v)===yCut?'#557890':'#cfdee9','stroke-dasharray':Math.abs(v)===yCut?'5 3':'2 5'});
      txt(l-6,Y(v)+4,F.fmt(v),'end');
    }
    txt(l,14,'Momentum · 趋势净票');txt((l+r)/2,height-4,'Value · 估值偏离（对数百分点）','middle');
    for(const p of valid){
      const old=points[p.i-1];
      if(old?.valid && F.previous(p.d)===old.d && F.adjacent(p.r,old.d))
        line(X(old.x),Y(old.y),X(p.x),Y(p.y),{stroke:'#387fae','stroke-width':2,'data-segment':p.d});
    }
    for(const p of valid)svg(graph,'circle',{cx:X(p.x),cy:Y(p.y),r:4,fill:p.i===valid.at(-1).i?'#123e66':'#6a9cbf',stroke:'white','stroke-width':1,'data-day':p.d});
    const crossX=line(l,t,l,b,{stroke:'#5483a2','stroke-dasharray':'2 3'});
    const crossY=line(l,t,r,t,{stroke:'#5483a2','stroke-dasharray':'2 3'});
    const ring=svg(graph,'circle',{r:7,fill:'none',stroke:'#086cad','stroke-width':2});
    slider.max=String(points.length-1);slider.disabled=points.length<=1;
    function inspect(i){
      const p=points[i];slider.value=String(i);
      slider.setAttribute('aria-valuetext',p.d);
      const read=get('trRead');
      read.textContent=scope+' · '+p.d+' 收盘　'+(p.valid?
        'Value '+F.fmt(p.x)+' 对数百分点，Momentum '+F.fmt(p.y)+' 票。'+
        (p.x>=xCut?'估值偏低':p.x<=-xCut?'估值偏贵':'估值中性')+'，'+(p.y>=yCut?'趋势向上':p.y<=-yCut?'趋势向下':'趋势中性')+'。':'缺少有效坐标。');
      for(const n of [ring,crossX,crossY])n.setAttribute('visibility',p.valid?'visible':'hidden');
      if(!p.valid)return;
      ring.setAttribute('cx',X(p.x));ring.setAttribute('cy',Y(p.y));
      for(const k of ['x1','x2'])crossX.setAttribute(k,X(p.x));
      for(const k of ['y1','y2'])crossY.setAttribute(k,Y(p.y));
    }
    function nearest(e){
      const box=graph.getBoundingClientRect(),px=(e.clientX-box.left)*width/box.width,py=(e.clientY-box.top)*height/box.height;
      let target=valid[0],best=Infinity;
      for(const p of valid){const distance=Math.hypot(X(p.x)-px,Y(p.y)-py);if(distance<=best){best=distance;target=p;}}
      inspect(target.i);
    }
    graph.onpointermove=nearest;graph.onpointerdown=nearest;
    slider.oninput=()=>inspect(Number(slider.value));inspect(points.length-1);
  }
  window.setStyleTrajectoryAsset=id=>{asset=id;draw();};
  [day,period].forEach(c=>c.addEventListener('change',draw));
  let width=root.clientWidth;
  new ResizeObserver(()=>{if(root.clientWidth!==width){width=root.clientWidth;draw();}}).observe(root);
  draw();
})();
