(() => {
  const source = window.marketStyleObservations;
  if (!source) return;
  const get = id => document.getElementById(id);
  const date = get('smDate'), wing = get('smWing');
  const F=window.StyleFactors;
  const choice=get('stageAsset');
  let active=choice.value;
  const finite = Number.isFinite;
  const fmt = (value, digits = 3) => Number(value).toLocaleString('zh-CN', {maximumFractionDigits: digits});
  const signed = value => (value > 0 ? '+' : '') + fmt(value);
  const span = (start, end, step) => Array.from({length: Math.round((end-start)/step)+1}, (_, i) => start+i*step);
  const colors = ['#745792','#a06434','#527597','#287f74'];
  const fills = ['#f2eef7','#faf0e6','#eaf2f9','#e8f4ef'];

  function element(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function svgNode(tag, attrs, parent, text) {
    const e = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [key,value] of Object.entries(attrs)) e.setAttribute(key, value);
    if (text != null) e.textContent = text;
    parent.append(e);
    return e;
  }

  function specs(rows) {
    const dir = 1, w = wing.querySelector(':checked').value;
    const wingName = w === 'up' ? '上行' : '下行';
    const moveName = w === 'up' ? '上涨' : '下跌';
    const plotted = rows.filter(r => finite(r.rank) && finite(r.spread));
    const previous=F.previous(date.value), prior=F.find(previous,active);
    const comparable=prior && F.adjacent(F.find(date.value,active),previous) && finite(F.values(prior,dir)[0]);
    const scaleRows=comparable?[...plotted,prior]:plotted;
    const peak = Math.max(1.35,...scaleRows.flatMap(r=>[r.up?.[0],r.down?.[0]]).filter(finite));
    const tailStep = peak <= 2 ? .25 : peak <= 4 ? .5 : 1;
    const top = Math.ceil(peak/tailStep)*tailStep;
    return [{
      id:'smCarry', xName:'有符号月差分位', yName:wingName+'尾部倍数',
      xLabel:'有符号月差分位', yLabel:(w==='up'?'大涨':'大跌')+'强度（相对自身历史，倍）',
      xCut:F.factors[0].cut, yCut:F.tailCut, bounds:[-110,110,0,top+tailStep*.16],
      xticks:[-100,-50,0,50,100], yticks:span(0,top,tailStep),
      coords:r => [F.values(r,dir)[0], r[w]?.[0] ?? null],
      titles:['仅'+wingName+'尾部增强','多头 Carry 与'+wingName+'尾部均达标','多头 Carry 与'+wingName+'尾部均未达标','仅多头 Carry 达标'],
      short:['仅尾部','两项兼具','两项未达标','多头 Carry'],
      xFmt:signed, yFmt:n=>fmt(n,4)+' 倍', missing:['有效月差分位',wingName+'尾部样本'],
      boundary:'有符号月差分位 ≥ +75，'+wingName+'尾部倍数 ≥ 1.20。同一天、同一品种切换大涨或大跌时，纵轴刻度相同。',
      explain:r => {
        const unit=r.symbol==='AU0'?'元/克':r.symbol==='AG0'?'元/千克':'元/吨';
        const tail=r[w];
        const legs=r.legs?'（'+r.legs[0]+' '+fmt(r.legs[2])+' − '+r.legs[1]+' '+fmt(r.legs[3])+'）':'';
        return [finite(r.spread)?'近月减次月 '+signed(r.spread)+' '+unit+legs+'。':'当日缺少有效的近月与次月价差。',
          tail?'五日'+moveName+'超出通常波幅的部分，近 24 期平均 '+fmt(tail[1],4)+'%，此前 120 期平均 '+fmt(tail[2],4)+'%。':'所选方向缺少有效的历史尾部样本。'].join('');
      }
    }];
  }

  const quadrant = (s,x,y) => (y >= s.yCut ? 0 : 2) + Number(x >= s.xCut);
  function coordinates(s,r) {
    const [x,y] = s.coords(r);
    return {r,x,y,q:finite(x) && finite(y) ? quadrant(s,x,y) : null};
  }
  function missingReason(s,p) {
    const reasons=s.missing.slice();
    if(s.id==='smCarry' && p.r.curveStatus==='missing') reasons[0]='同日有效分月收盘价';
    if(s.id==='smCarry' && p.r.curveStatus==='stale') reasons[0]='有效月差分位（一腿连续三次同价）';
    return [p.x,p.y].flatMap((v,i)=>finite(v)?[]:[reasons[i]]).join('、');
  }
  const previousDay=F.previous, consecutive=F.adjacent;
  function showSwitches(day,rows,charts) {
    const previous=previousDay(day), priorRows=source.rows[previous];
    const body=get('smEvents'), gaps=get('smGaps'), coverage=get('smCoverage');
    body.replaceChildren(); gaps.replaceChildren();
    const context='固定月差口径'+' · '+(wing.querySelector(':checked').value==='up'?'看大涨':'看大跌');
    const period=(previous?previous+' → ':'')+day+' 收盘 · '+context;
    get('smComparison').textContent=period;
    coverage.hidden=!priorRows;
    if(!priorRows){
      body.append(element('p','sm-switch-empty','缺少上一交易日的展示记录，无法比较。'));
      return;
    }
    const oldRows=new Map(priorRows.map(r=>[r.id,r]));
    const events=[], counts=[], markets=new Set();
    let comparable=0;
    for(const s of charts){
      const name='Carry × 尾部';
      const start=events.length;
      let compared=0;
      const skipped=[];
      for(const r of rows){
        const before=oldRows.get(r.id), p=coordinates(s,r), old=before && coordinates(s,before);
        const reasons=[];
        if(!old) reasons.push('前日无记录');
        else if(old.q===null) reasons.push('前日缺'+missingReason(s,old));
        if(p.q===null) reasons.push('当日缺'+missingReason(s,p));
        if(!reasons.length && !consecutive(r,previous)) reasons.push('缺连续收盘');
        if(reasons.length){skipped.push(r.name+'（'+reasons.join('，')+'）');continue;}
        compared++;
        if(old.q===p.q) continue;
        const changes=[];
        for(const [axis,cut,label,format] of [['x',s.xCut,s.xName,s.xFmt],['y',s.yCut,s.yName,s.yFmt]]){
          const high=p[axis]>=cut;
          if((old[axis]>=cut)===high) continue;
          changes.push(label+' '+format(old[axis])+' → '+format(p[axis])+'，'+(high?'上穿':'下穿')+' '+format(cut));
        }
        events.push({p,name,from:s.titles[old.q],to:s.titles[p.q],changes});
        markets.add(r.id);
      }
      counts.push(name+' '+compared+'/'+rows.length+'，'+(events.length-start)+' 次切换');
      comparable+=compared;
      gaps.append(element('p','',name+'　'+(skipped.length?'未比较　'+skipped.join('、'):'全部品种均可比较。')));
    }
    get('smSwitchCoverage').textContent='相邻收盘可比　'+counts.join('　·　');
    if(!events.length){
      body.append(element('p','sm-switch-empty',comparable?'可比品种当日没有换象限。':'缺少可比的相邻收盘记录。'));
      return;
    }
    get('smComparison').textContent=period+'　·　'+markets.size+' 个品种，'+events.length+' 次切换';
    const table=element('table','sm-switch-table'), head=table.createTHead().insertRow(), tbody=table.createTBody();
    for(const title of ['品种','矩阵','前一日 → 当日','跨过门槛的指标']) head.append(element('th','',title));
    for(const {p,name,from,to,changes} of events){
      const tr=tbody.insertRow();
      tr.insertCell().append(assetButton(p)); tr.insertCell().textContent=name;
      const migration=tr.insertCell(); migration.append(from+' → ',element('strong','',to));
      const evidence=tr.insertCell();
      for(const change of changes) evidence.append(element('div','',change));
    }
    const scroll=element('div','sm-switch-scroll'); scroll.append(table); body.append(scroll);
  }
  function choose(id, restore) {
    if(choice.value!==id){choice.value=id;choice.dispatchEvent(new Event('change'));}
    else draw();
    if (restore) get(restore)?.querySelector('[data-market="'+id+'"]')?.focus({preventScroll:true});
  }
  function assetButton(p) {
    const b = element('button','sm-name',p.r.name);
    b.type='button'; b.dataset.market=p.r.id;
    b.setAttribute('aria-pressed', String(p.r.id===active));
    b.onclick=ev=>choose(p.r.id,ev.detail===0?b.parentElement.closest('[id]')?.id:null);
    return b;
  }

  function reading(s, points, day) {
    const note=get(s.id+'Note'), missing=get(s.id+'Miss');
    const p=points.find(a=>a.r.id===active) || points[0];
    const side=wing.querySelector(':checked').value==='up'?'大涨':'大跌';
    get('tailHeightTitle').textContent='现在看'+side+'。点越高，这个品种近期的'+side+'相对自身历史越突出。';
    get('tailHeightExample').textContent=p.r.name+' · 大涨 '+F.ratio(p.r.up?.[0])+'，大跌 '+F.ratio(p.r.down?.[0])+'。1 倍表示与自身历史平均相同，1.20 倍起标为增强。';
    const title=element('div','sm-read-head');
    const titleText=element('h4','',p.r.name);
    titleText.append(element('small','',p.r.symbol));
    const link=element('a','','品种详情 ↗'); link.href=F.url('asset.html',day,1,p.r.id,'styleTrajectory');
    title.append(titleText,link);
    const corners=['左上','右上','左下','右下'];
    const state=element('div','sm-state',p.q===null?'缺少坐标，象限待核':corners[p.q]+' · '+s.titles[p.q]);
    state.style.color=p.q===null?'#57728a':colors[p.q];
    const numbers=element('dl','sm-numbers');
    for(const [label,v,format] of [[s.xName,p.x,s.xFmt],[s.yName,p.y,s.yFmt]]){
      numbers.append(element('dt','',label),element('dd','',finite(v)?format(v):'缺数据'));
    }
    note.replaceChildren(title,state);
    if(p.q!==null){
      const carry=p.x>=s.xCut?'近月升水足够突出，多头展期条件有利':p.x<0?'近月比次月便宜，期限结构偏向空头':'近月升水未达到多头 Carry 门槛';
      const move=side==='大跌'?'跌幅':'涨幅';
      const tail=p.y>=s.yCut?'至少比历史高 20%，达到增强线':'低于历史基准的 1.20 倍，尚未达到增强线';
      note.append(element('p','tail-reading',day+' 收盘，'+carry+'。近期五日'+move+'超过通常波幅的部分，平均值'+tail+'。'));
    }
    note.append(numbers,element('p','sm-explanation',s.explain(p.r)));
    const previous=previousDay(day);
    const prior=source.rows[previous]?.find(r=>r.id===p.r.id);
    if(prior && p.q!==null && consecutive(p.r,previous)){
      const old=coordinates(s,prior);
      if(old.q!==null){
        const dx=Math.sign(p.x-old.x),dy=Math.sign(p.y-old.y);
        const arrows=[['↙','↓','↘'],['←','·','→'],['↖','↑','↗']];
        const drift=element('p','stage-compass');
        drift.append(element('b','',arrows[dy+1][dx+1]),
          element('span','','月差分位'+(dx>0?'上升':dx<0?'下降':'持平')+'，'+s.yName+(dy>0?'上升':dy<0?'下降':'持平')));
        note.append(drift,element('p','sm-previous',previous+' → '+day+'　'+s.titles[old.q]+(old.q===p.q?' · 象限延续':' → '+s.titles[p.q])));
        const crossed=F.tailCrossing(old.y,p.y);
        if(crossed)note.append(element('p','tail-crossing',s.yName+crossed+'。'+previous+' 为 '+s.yFmt(old.y)+'，'+day+' 为 '+s.yFmt(p.y)+'。'));
      }
    }
    const groups=element('div','sm-groups');
    for(const i of [1,0,3,2]){
      const members=points.filter(m=>m.q===i);
      const row=element('div','sm-group'), text=element('strong','',s.titles[i]);
      text.style.setProperty('--sm-color',colors[i]); row.append(text);
      const names=element('span','sm-names');
      if(!members.length) names.textContent='无';
      for(const m of members) names.append(assetButton(m));
      row.append(names); groups.append(row);
    }
    note.append(groups);
    const absent=points.filter(m=>m.q===null);
    missing.replaceChildren();
    const reasons=new Map();
    for(const m of absent){
      const reason=missingReason(s,m); if(!reasons.has(reason)) reasons.set(reason,[]);
      reasons.get(reason).push(m);
    }
    const dataSource='CTA 月差与主连日线';
    missing.append(element('span','sm-coverage',day+' 收盘 · '+dataSource+' · '+(points.length-absent.length)+' / '+points.length+' 个品种有坐标'));
    for(const [reason,members] of reasons){
      const row=element('span','sm-missing-group');
      row.append('缺'+reason+' · ',...members.map(assetButton)); missing.append(row);
    }
  }

  // Evaluate label positions in screen pixels. Only labels may move.
  const overlap = (a,b) => Math.max(0,Math.min(a.r,b.r)-Math.max(a.l,b.l))*Math.max(0,Math.min(a.b,b.b)-Math.max(a.t,b.t));
  function placeLabels(points, box, reserved, size) {
    const assigned=[...reserved];
    const markers=points.map(p=>({l:p.px-6,r:p.px+6,t:p.py-6,b:p.py+6}));
    const result=new Map();
    const order=[...points].sort((a,b)=>Number(b.r.id===active)-Number(a.r.id===active) || a.px-b.px);
    for(const p of order){
      const width=size*p.r.name.length+4;
      let best, min=Infinity;
      for(const distance of [0,12,24,37,52,70]){
        for(const [dx,dy] of [[1,-.6],[-1,-.6],[1,.9],[-1,.9],[0,-1],[0,1],[1,0],[-1,0]]){
          const left=p.px+dx*(8+distance)-(dx<0?width:dx===0?width/2:0);
          const middle=p.py+dy*(10+distance);
          const l=Math.max(box.l+2,Math.min(box.r-width-2,left));
          const t=Math.max(box.t+2,Math.min(box.b-size-4,middle-size/2));
          const candidate={l,r:l+width,t,b:t+size+3};
          const cost=assigned.reduce((v,b)=>v+overlap(candidate,b)*8,0)
                   +markers.reduce((v,b)=>v+overlap(candidate,b)*18,0)
                   +Math.hypot(l-left,t-(middle-size/2))+distance*.45;
          if(cost<min){min=cost;best=candidate;}
        }
      }
      result.set(p.r.id,best); assigned.push(best);
    }
    return result;
  }

  function plot(s, all, day) {
    const root=get(s.id);
    const width=Math.max(260,Math.floor(root.clientWidth)), small=width<540;
    const height=small?305:340, size=small?11:12;
    const box={l:small?33:43,r:width-(small?11:17),t:32,b:height-48};
    const [xmin,xmax,ymin,ymax]=s.bounds;
    const X=x=>box.l+(x-xmin)/(xmax-xmin)*(box.r-box.l);
    const Y=y=>box.b-(y-ymin)/(ymax-ymin)*(box.b-box.t);
    const xc=X(s.xCut),yc=Y(s.yCut);
    root.replaceChildren();
    const chart=svgNode('svg',{viewBox:'0 0 '+width+' '+height,width:'100%',height,role:'group','aria-label':s.xLabel+' × '+s.yLabel},root);
    const text=(x,y,str,cls,more={})=>svgNode('text',{x,y,class:cls,...more},chart,str);
    const line=(x1,y1,x2,y2,cls)=>svgNode('line',{x1,y1,x2,y2,class:cls},chart);
    text(box.l,16,s.yLabel,'sm-axis-title');
    text(box.r,height-5,s.xLabel,'sm-axis-title',{'text-anchor':'end'});
    const regions=[[box.l,box.t,xc,yc],[xc,box.t,box.r,yc],[box.l,yc,xc,box.b],[xc,yc,box.r,box.b]];
    regions.forEach(([x,y,r,b],i)=>svgNode('rect',{x,y,width:r-x,height:b-y,fill:fills[i]},chart));
    const xticks=s.xticks.filter((_,i)=>!small || s.xticks.length<8 || i%2===0);
    for(const n of [...new Set([...xticks,s.xCut])]){
      if(n!==s.xCut) line(X(n),box.t,X(n),box.b,'sm-gridline');
      if(n===s.xCut || Math.abs(X(n)-xc)>23) text(X(n),box.b+17,n===s.xCut?signed(n):fmt(n),
        n===s.xCut?'sm-cut-tick':'sm-tick',{'text-anchor':'middle'});
    }
    for(const n of [...new Set([...s.yticks,s.yCut])]){
      if(n!==s.yCut) line(box.l,Y(n),box.r,Y(n),'sm-gridline');
      if(n===s.yCut || Math.abs(Y(n)-yc)>15) text(box.l-6,Y(n)+4,fmt(n),
        n===s.yCut?'sm-cut-tick':'sm-tick',{'text-anchor':'end'});
    }
    line(box.l,box.b,box.r,box.b,'sm-axis'); line(box.l,box.t,box.l,box.b,'sm-axis');
    line(xc,box.t,xc,box.b,'sm-boundary'); line(box.l,yc,box.r,yc,'sm-boundary');
    const points=all.filter(p=>p.q!==null).map(p=>({...p,px:X(p.x),py:Y(p.y)}));
    const reserved=[];
    regions.forEach(([l,t,r,b],i)=>{
      const short=small || r-l<137;
      const name=short?s.short[i]:s.titles[i];
      const right=i%2===1, top=i<2;
      const n=text(0,0,name,'sm-quadrant',{fill:colors[i]});
      const labelWidth=n.getBBox().width;
      const xs=right?[r-6-labelWidth,l+6]:[l+6,r-6-labelWidth];
      const ys=top?[t+15,b-7]:[b-7,t+15];
      let best, min=Infinity;
      for(const y of ys) for(const x of xs){
        const crowd=points.reduce((sum,p)=>sum+Math.max(0,24-Math.hypot(
          Math.max(x-p.px,p.px-x-labelWidth,0),Math.max(y-12-p.py,p.py-y,0))),0);
        if(crowd<min){min=crowd;best={x,y};}
      }
      n.setAttribute('x',best.x);n.setAttribute('y',best.y);
      const rect=n.getBBox(); reserved.push({l:rect.x-3,r:rect.x+rect.width+3,t:rect.y-2,b:rect.y+rect.height+2});
    });
    const selectedPoint=points.find(p=>p.r.id===active), prev=F.previous(day), prior=F.find(prev,active);
    if(selectedPoint && prior && F.adjacent(selectedPoint.r,prev)){
      const old=coordinates(s,prior);
      if(old.q!==null){
        const x0=X(old.x), y0=Y(old.y), dx=selectedPoint.px-x0, dy=selectedPoint.py-y0;
        const distance=Math.hypot(dx,dy), changed=old.q!==selectedPoint.q;
        const trace=svgNode('g',{'data-trace':active,'data-prev':prev,'data-from-x':old.x,'data-from-y':old.y,
          'data-to-x':selectedPoint.x,'data-to-y':selectedPoint.y,'data-switched':changed,'pointer-events':'none'},chart);
        const ink=changed?'#a34b1d':'#35658b';
        if(distance>0){
          svgNode('line',{x1:x0,y1:y0,x2:selectedPoint.px,y2:selectedPoint.py,stroke:ink,'stroke-width':changed?3.5:1.8},trace);
          if(distance>13){
            const ux=dx/distance,uy=dy/distance,offset=distance>35?Math.min(32,distance*.35):6,tipX=selectedPoint.px-offset*ux,tipY=selectedPoint.py-offset*uy;
            const len=changed?10:7,half=changed?5:3.5;
            const bx=tipX-len*ux,by=tipY-len*uy;
            svgNode('polygon',{points:[[tipX,tipY],[bx-half*uy,by+half*ux],[bx+half*uy,by-half*ux]].map(p=>p.join(',')).join(' '),fill:ink},trace);
          }
        }
        svgNode('circle',{cx:x0,cy:y0,r:distance<1?10:5,fill:'none',stroke:ink,'stroke-width':1.8},trace);
      }
    }
    const labels=placeLabels(points,box,reserved,size);
    const guides=svgNode('g',{class:'sm-cross',visibility:'hidden','pointer-events':'none'},chart);
    const vertical=svgNode('line',{y1:box.t,y2:box.b},guides);
    const horizontal=svgNode('line',{x1:box.l,x2:box.r},guides);
    const tip=element('div','sm-tip'); tip.hidden=true;root.append(tip);
    function inspect(p){
      vertical.setAttribute('x1',p.px);vertical.setAttribute('x2',p.px);
      horizontal.setAttribute('y1',p.py);horizontal.setAttribute('y2',p.py);
      guides.setAttribute('visibility','visible');tip.hidden=false;
      tip.replaceChildren(element('b','',p.r.name+' · '+day),
        element('span','',s.xName+'　'+s.xFmt(p.x)),element('span','',s.yName+'　'+s.yFmt(p.y)));
      tip.style.left=Math.max(2,Math.min(width-tip.offsetWidth-2,p.px+12))+'px';
      tip.style.top=Math.max(1,p.py-tip.offsetHeight-10)+'px';
    }
    function hide(){guides.setAttribute('visibility','hidden');tip.hidden=true;}
    const map=new Map(points.map(p=>[p.r.id,p]));
    for(const p of [...points].sort((a,b)=>Number(a.r.id===active)-Number(b.r.id===active))){
      const selected=p.r.id===active, b=labels.get(p.r.id);
      const g=svgNode('g',{class:'sm-dot'+(selected?' selected':''),role:'button',tabindex:0,'aria-pressed':selected,
        'aria-label':[p.r.name,day,s.xName+s.xFmt(p.x),s.yName+s.yFmt(p.y),s.titles[p.q]].join('，'),
        'data-market':p.r.id,'data-x':p.x,'data-y':p.y,'data-quadrant':p.q},chart);
      const endX=Math.max(b.l+2,Math.min(b.r-2,p.px)),endY=Math.max(b.t,Math.min(b.b,p.py));
      if(Math.hypot(p.px-endX,p.py-endY)>12) svgNode('line',{x1:p.px,y1:p.py,x2:endX,y2:endY,stroke:colors[p.q],class:'sm-leader'},g);
      if(selected) svgNode('circle',{cx:p.px,cy:p.py,r:8.5,class:'sm-ring'},g);
      svgNode('circle',{cx:p.px,cy:p.py,r:5,fill:colors[p.q],class:'sm-marker'},g);
      svgNode('circle',{cx:p.px,cy:p.py,r:9,fill:'transparent'},g);
      svgNode('text',{x:b.l+2,y:b.t+size,'font-size':size,class:'sm-point-name'},g,p.r.name);
      g.onfocus=()=>inspect(p);g.onblur=hide;
      g.onkeydown=ev=>{
        if(ev.key==='Enter'||ev.key===' '){ev.preventDefault();choose(p.r.id,s.id);}
        if(ev.key==='Escape') hide();
      };
    }
    function target(ev) {
      const hit=ev.target.closest('[data-market]');
      if(hit) return map.get(hit.dataset.market);
      const rc=chart.getBoundingClientRect(),x=(ev.clientX-rc.left)*width/rc.width,y=(ev.clientY-rc.top)*height/rc.height;
      let nearest,delta=20;
      for(const p of points){const d=Math.hypot(p.px-x,p.py-y);if(d<delta){delta=d;nearest=p;}}
      return nearest;
    }
    chart.onpointermove=ev=>{const p=target(ev);if(p) inspect(p);else hide();};
    chart.onpointerleave=hide;
    chart.onclick=ev=>{const p=target(ev);if(p) choose(p.r.id);};
  }

  function draw(){
    active=choice.value;
    const day=date.value, rows=source.rows[day];
    const charts=specs(rows);
    showSwitches(day,rows,charts);

    for(const s of charts){
      const points=rows.map(r=>coordinates(s,r));
      reading(s,points,day);
      const cutoff=element('p','sm-cutoff', '象限分界 · '+s.boundary);
      const container=get(s.id);
      plot(s,points,day);
      container.append(cutoff);
    }
  }
  [date,wing,choice].forEach(c=>c.addEventListener('change',draw));
  let lastWidth=get('smCarry').clientWidth;
  new ResizeObserver(()=>{
    const current=get('smCarry').clientWidth;
    if(current!==lastWidth){lastWidth=current;draw();}
  }).observe(get('smCarry'));
  draw();
})();
