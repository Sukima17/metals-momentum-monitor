(() => {
  const F=window.StyleFactors;
  if(!F) return;
  const D=window.StyleDecision;
  const {el,factors,fmt,ratio}=F, get=id=>document.getElementById(id);
  const date=get('smDate'), priority=get('sbPriority');
  F.controls(date);
  let column=0, order=-1;
  const headerButtons=[...document.querySelectorAll('[data-sort]')];
  function link(text,href){const a=el('a','',text); a.href=href; return a;}
  const choice=get('stageAsset'), wing=get('smWing');
  for(const r of F.rows(date.value))choice.add(new Option(r.name+' · '+r.symbol,r.id));
  const requested=F.params.get('id') || (location.hash.startsWith('#card-')?location.hash.slice(6):'copper');
  if(F.find(date.value,requested))choice.value=requested;
  if(F.params.get('wing')==='down')wing.querySelector('[value="down"]').checked=true;

  function selectFrom(id,anchor){
    const a=link(anchor==='card'?'品种分析卡':'查看阶段','#'+(['card','stage'].includes(anchor)?anchor+'-'+id:anchor));
    a.onclick=()=>{if(choice.value!==id){choice.value=id;choice.dispatchEvent(new Event('change'));}};
    return a;
  }
  function runLength(day,id,state){
    let r=F.find(day,id), d=day, count=0;
    if(!r)return 0;
    const current=state(r);
    while(r && current!==null && state(r)===current){
      count++;
      const prev=F.previous(d);
      if(!F.adjacent(r,prev))break;
      d=prev;r=F.find(d,id);
    }
    return count;
  }
  function route(parent,title,priorState,current,comparable,duration,oldDay,day){
    const row=el('div','stage-route'), titleBox=el('div','stage-route-title',title);
    const previous=el('div','stage-stop');
    previous.append(el('small','',(oldDay||'前日')+' 收盘'),el('span','',priorState||'待归类'));
    const now=el('div','stage-stop stage-current');
    now.append(el('small','',day+' 收盘'),el('strong','',current||'待归类'));
    const status=!comparable?'不可比':current!==priorState?'已切换':'延续';
    const marker=el('span','stage-transition',status);
    marker.dataset.status=status;
    if(duration===null)row.classList.add('model-route');
    const durationText=duration===null?'主模型收盘判断':duration?'连续观测 '+duration+' 个收盘':'当日资料不足';
    titleBox.append(el('small','',durationText));
    row.append(titleBox,previous,marker,now);parent.append(row);
  }
  function nextBoundary(x,y,ox,oy,key){
    const positions=[x,y], prior=[ox,oy], cuts=[factors[0].cut,F.tailCut];
    const checks=[];
    for(let i=0;i<2;i++){
      const v=positions[i],a=prior[i],cut=cuts[i];
      if((v>=cut)!==(a>=cut) || Math.abs(v-cut)>=Math.abs(a-cut))continue;
      const wasHigh=v>=cut, next=positions.map((value,j)=>value>=cuts[j]);
      next[i]=!wasHigh;
      const label=i===0?'月差分位':(key==='up'?'上行':'下行')+'尾部';
      const cutoff=i===0?'+75':'1.20 倍';
      checks.push(label+(wasHigh?'若跌破 ':'若升至 ')+cutoff+'，另一轴维持当前状态，将进入「'+F.tailName(...next,key)+'」。');
    }
    return checks.join(' ');
  }
  function describeStage(item,day,dir,panel){
    const get=name=>panel.querySelector('[data-field="'+name+'"]');
    const {r,before,v}=item, prev=F.previous(day), old=F.find(prev,r.id), key=wing.querySelector(':checked').value;
    const tailLabel=key==='up'?'上行':'下行';
    get('stageTitle').textContent=r.name+' · 当前阶段';
    get('stageCard').href='#card-'+r.id;
    const routes=get('stageRoutes');routes.replaceChildren();
    const styleState=r=>{const v=F.values(r,dir);return v.every(Number.isFinite)?D.phase(v):null;};
    const tailState=r=>F.tailPhase(r,dir,key);
    const m=item.model,oldModel=item.oldModel;
    get('modelSelected').textContent='模型'+D.direction(m)+' · 开仓条件'+D.gate(m)+'。'+
      (m?m.action+'。'+(m.blocks.length?'门槛：'+m.blocks.join('、')+'。':'')+(m.side?'最大反向证据：':'观望原因：')+D.counter(m,v)+'。数据来自'+m.source+'。':'当日没有可核对的主模型收盘记录。');
    route(routes,'模型方向',oldModel?D.direction(oldModel):null,m?D.direction(m):null,!!m&&!!oldModel,null,prev,day);
    route(routes,'固定风格',old?D.phase(before):null,D.phase(v),item.complete,
      runLength(day,r.id,styleState),prev,day);
    const lastTail=tailState(old), nowTail=tailState(r);

    const watch=get('stageWatch');watch.replaceChildren();
    if(item.ok && nowTail && lastTail){
      const x=v[0], y=r[key][0], ox=before[0], oy=old[key][0];
      const desc=(v,a)=>v>a?'上升':v<a?'回落':'持平';
      const direction='月差分位'+desc(x,ox)+'，'+tailLabel+'尾部'+desc(y,oy)+'。';
      const follow=nextBoundary(x,y,ox,oy,key);
      watch.append(el('b','','本日移动　'),direction);
      if(follow)watch.append(el('b','','　下一道分界　'),follow);
      else if(nowTail!==lastTail)watch.append('已从「'+lastTail+'」切到「'+nowTail+'」。');
      else watch.append('当前象限延续。');
    }else watch.textContent=nowTail?'当前象限已确认，缺少可比的前收盘，移动方向待核。':'当日月差分位或所选尾部缺少有效读数，象限待核。';
    const evidence=get('stageEvidence');evidence.replaceChildren();
    for(const [i,f] of [...factors,{name:'上行尾部',cut:F.tailCut},{name:'下行尾部',cut:F.tailCut}].entries()){
      const wingKey=i===3?'up':'down', a=i>=3?old?.[wingKey]?.[0]:before[i], b=i>=3?r[wingKey]?.[0]:v[i];
      const meter=i>=3?ratio:fmt, motion=i>=3?F.drift(item.ok?a:null,b,f.cut):fixedMotion(item.ok?a:null,b);

      const point=el('span','stage-metric');
      const msg=item.ok && Number.isFinite(a)&&Number.isFinite(b)?meter(a)+' → '+meter(b):'当前 '+(i>=3?F.tailText(r,wingKey):meter(b));
      point.append(el('b','',f.name),el('span','',msg),el('small','',motion.arrow+' '+motion.text+' · 门槛 '+(i<3?'±'+f.cut:meter(f.cut))));
      evidence.append(point);
    }
  }
  function missing(r,i) {
    if(i>0 && r.close===null)return F.tailGap(r);
    if(i===0 && r.curveStatus==='stale') return '月差分位待核（一腿连续三次同价）';
    return '缺'+factors[i].missing;
  }
  function thresholdReadings(v) {
    // Compare distance only within each indicator's native scale.
    return factors.flatMap((f,i)=>Number.isFinite(v[i])?[f.name+' '+fmt(v[i])+' / ±'+f.cut]:[]).join(' · ');
  }
  function fixedMotion(a,b){
    if(!Number.isFinite(a)||!Number.isFinite(b))return {arrow:'',text:'无可比读数'};
    return b>a?{arrow:'↑',text:'读数上升'}:b<a?{arrow:'↓',text:'读数下降'}:{arrow:'→',text:'读数持平'};
  }
  function weekPath(day,id,dir){
    const end=F.dates.indexOf(day), days=F.dates.slice(Math.max(0,end-5),end+1);
    const spans=[];
    for(const d of days){
      const r=F.find(d,id), v=F.values(r,dir), last=spans.at(-1);
      const state=v.every(Number.isFinite)?D.phase(v):'数据不全';
      const broken=!!last && (!F.adjacent(r,last.end) || F.previous(d)!==last.end);
      if(last && last.state===state && !broken) last.end=d;
      else spans.push({start:d,end:d,state,broken});
    }
    return spans.map((s,i)=>(i?(s.broken?' ｜ 缺连续收盘 ｜ ':s.state==='数据不全'||spans[i-1].state==='数据不全'?' ｜ ':' → '):'')+
      s.start.slice(5)+(s.end===s.start?'':' 至 '+s.end.slice(5))+' '+s.state).join('');
  }
  function card(item,day,dir){
    const {r,v}=item;
    const box=el('article','sb-card'); box.id='card-'+r.id; box.tabIndex=-1;
    const head=el('header'), title=el('h3','',r.name);
    title.append(el('small','',r.symbol)); head.append(title,el('span','sb-state',D.phase(v)));box.append(head);
    const line=(key,content)=>{const p=el('p');p.append(el('b','',key+'　'),content);box.append(p);};
    const prev=F.previous(day), old=F.find(prev,r.id), key=wing.querySelector(':checked').value;
    const present=F.tailPhase(r,dir,key), prior=F.tailPhase(old,dir,key);
    if(item.ok && present && prior){
      const move=(a,b)=>b>a?'↑':b<a?'↓':'→';
      line(key==='up'?'上行翼阶段':'下行翼阶段',prior+(prior===present?' · 延续':' → '+present+' · 已切换')+
        '。月差分位 '+move(item.before[0],v[0])+'，尾部倍数 '+move(old[key][0],r[key][0])+'。');
    }else line(key==='up'?'上行翼阶段':'下行翼阶段',(present || '待归类')+' · 缺少可比的两日坐标。');
    line('模型',D.direction(item.model)+' · 开仓条件'+D.gate(item.model)+'。'+(item.model?.blocks.join('、')||''));
    line(item.model?.side===0?'观望原因':'反向证据',D.counter(item.model,v));
    if(item.modelTurn)line('模型转向',D.direction(item.oldModel)+' → '+D.direction(item.model));
    line('风格变化',item.event || (item.complete?'三项达标状态延续。':item.ok?'部分指标缺数，只比较两日齐全项。':'缺少连续收盘，暂无切换判断。'));
    if(item.event && item.complete)line('组合',D.phase(item.before)+' → '+D.phase(v));
    if(item.evidence.length) box.append(el('p','sb-evidence',item.evidence.join('；')));
    const unit=r.symbol==='AU0'?'元/克':r.symbol==='AG0'?'元/千克':'元/吨';
    if(Number.isFinite(r.spread)){
      const legs=r.legs?'（'+r.legs[0]+' − '+r.legs[1]+'）':'';
      line('月差',fmt(r.spread)+' '+unit+legs);
    }
    line('两翼', '上行 '+F.tailText(r,'up')+' · 下行 '+F.tailText(r,'down')+
      (item.tails.length?'。'+item.tails.join('、'):'。'));
    const gaps=v.flatMap((x,i)=>Number.isFinite(x)?[]:[missing(r,i)]);
    if(gaps.length)line('待核',gaps.join('、'));
    const detail=el('details','sb-history');detail.append(el('summary','','最近五个收盘间隔的路径与门槛'),
      el('p','',weekPath(day,r.id,dir)),el('p','','下次收盘核对当前值 / 门槛　'+(thresholdReadings(v)||'待补数')));
    const phaseLink=selectFrom(r.id,'stage'), riskLink=selectFrom(r.id,'carry-convexity');
    riskLink.textContent='查看尾部象限 →';
    const foot=el('footer');foot.append(phaseLink);foot.append(link('Value × Momentum 轨迹 ↗',F.url('asset.html',day,dir,r.id,'styleTrajectory')),
      riskLink);
    box.append(detail,foot); return box;
  }
  function readingLabel(r,i){
    if(i===0)return r.spread>0?'近月比次月贵':r.spread<0?'近月比次月便宜':'近月与次月同价';
    if(i===1){
      const premium=100*Math.expm1(-r.value/100);
      const pct=Math.abs(premium).toLocaleString('zh-CN',{maximumFractionDigits:1});
      if(Number(pct)===0)return '贴近五年前均价';
      return '比五年前均价'+(premium>0?'高':'低')+'约 '+pct+'%';
    }
    if(Math.abs(r.votes)===8)return r.votes>0?'8 票全部看涨':'8 票全部看跌';
    return r.votes===0?'多空净票为零':(r.votes>0?'看涨':'看跌')+'净 '+Math.abs(r.votes)+' 票';
  }
  function strength(cell,v,i,max,prior,r){
    if(!Number.isFinite(v)){cell.append(el('span','sb-na','—'),el('small','sb-meaning',missing(r,i)));return;}
    const status=Math.abs(v)>=factors[i].cut?'达标':'';
    cell.append(el('span','sb-number '+(v>0?'positive':v<0?'negative':''),fmt(v)),el('small','sb-hit',status));
    if(Number.isFinite(prior)){
      const move=fixedMotion(prior,v), mark=el('span','stage-delta',move.arrow);
      mark.title=fmt(prior)+' → '+fmt(v)+' · '+move.text;cell.append(mark);
    }
    const track=el('span','sb-track'), bar=el('i',v>=0?'positive':'negative');
    const width=Math.min(.5,Math.abs(v)/max*.5)*100;
    bar.style.width=width+'%';bar.style.left=(v>=0?50:50-width)+'%';
    track.append(bar);cell.append(track,el('small','sb-meaning',readingLabel(r,i)));
  }
  function decisionRows(items,day,prev){
    const body=get('decisionRows');body.replaceChildren();
    const counts={long:0,short:0,wait:0,ready:0,known:0,paired:0};
    const ranked=items.slice().sort((a,b)=>D.changePriority(b)-D.changePriority(a) ||
      Number(!!b.model?.ready)-Number(!!a.model?.ready));
    for(const item of ranked){
      const {r,v,model:m,oldModel:old}=item, tr=document.createElement('tr');tr.dataset.market=r.id;
      const a=selectFrom(r.id,'stage');a.textContent=r.name;
      const name=tr.insertCell(),price=r.close??r.observed1500;
      name.append(a);
      if(Number.isFinite(price)){
        const unit=r.symbol==='AU0'?'元/克':r.symbol==='AG0'?'元/千克':'元/吨';
        name.append(el('small','',price.toLocaleString('zh-CN')+' '+unit));
      }
      name.append(el('small','',F.priceLabel(r)));
      const direction=tr.insertCell();direction.className='decision-direction';
      direction.title=m?[old && prev+' '+old.source,day+' '+m.source].filter(Boolean).join(' · '):'缺少可核对的当日模型记录';
      direction.append(el('strong','bias-tag '+(!m?'':m.side<0?'bias-short':m.side>0?'bias-long':'bias-flat'),D.direction(m)),el('small','',!m?'缺当日收盘快照':!old?'缺前收盘记录':item.modelTurn?
        '模型转向 '+D.direction(old)+' → '+D.direction(m):'模型方向延续'));
      const entry=tr.insertCell();entry.append(el('b',m?.ready?'gate-ready':'',D.gate(m)),
        el('small','',m?.blocks[0] || (m?.ready?'收盘门槛通过':'')));
      const counter=tr.insertCell();counter.dataset.label=m?.side===0?'观望原因':'最大反向证据';counter.textContent=D.counter(m,v);
      const opposite=D.strongestOpposite(m,v);
      if(opposite)counter.append(el('small','',readingLabel(r,opposite.i)));
      const current=tr.insertCell();current.className='decision-style';
      const gaps=factors.filter((f,i)=>!Number.isFinite(v[i])).map(f=>f.name);
      current.append(el('span','',D.phase(v)));
      if(gaps.length)current.append(el('small','',gaps.join('、')+' 待核'));
      const change=tr.insertCell();change.className='decision-style-change';
      const comparable=v.some((x,i)=>Number.isFinite(x)&&Number.isFinite(item.before[i]));
      change.textContent=item.event || (!item.ok?'无相邻收盘':item.complete?'风格延续':
        comparable?'可比项延续，其余待核':'缺少可比指标');
      if(item.event){
        change.append(el('small','',item.complete?D.phase(item.before)+' → '+D.phase(v):'仅列可比项'));
        change.append(el('small','',item.evidence.join('；')));
      }
      const priorRow=item.ok?F.find(prev,r.id):null;
      for(const wingKey of ['up','down']){
        const x=r[wingKey]?.[0],cell=tr.insertCell();cell.dataset.wing=wingKey==='up'?'上行':'下行';cell.append(el('b','',F.tailText(r,wingKey)));
        const prior=priorRow?.[wingKey]?.[0],crossing=F.tailCrossing(prior,x);
        if(crossing){
          const target=new URLSearchParams({styleDate:day,id:r.id,wing:wingKey});
          const detail=el('small');detail.append(link(crossing,'?'+target+'#carry-convexity'));
          cell.append(detail,el('small','','前收盘 '+ratio(prior)));
        }
        else if(Number.isFinite(x))cell.append(el('small','',x>=F.tailCut?'达到增强线':'低于增强线'));
      }
      if(m){counts.known++;counts[m.side>0?'long':m.side<0?'short':'wait']++;if(m.ready)counts.ready++;if(old)counts.paired++;}
      body.append(tr);
    }
    const changes=items.filter(i=>D.changePriority(i)>0);
    const closed=items.filter(i=>Number.isFinite(i.r.close)).length;
    const observed=items.filter(i=>!Number.isFinite(i.r.close)&&Number.isFinite(i.r.observed1500)).length;
    const unpriced=items.length-closed-observed;
    get('priceCoverage').textContent='当日价格 '+(closed+observed)+'/'+items.length+'　·　日线已确认 '+closed+
      '　·　15:00 已观测、待日线确认 '+observed+(unpriced?'　·　无价格记录 '+unpriced:'');
    get('decisionChanges').textContent=changes.length?'优先显示 '+changes.length+' 个有变化的品种 · 模型转向 '+changes.filter(i=>i.modelTurn).length+' 个 · 风格变化 '+changes.filter(i=>i.event).length+' 个':'相邻可比收盘中未发现模型转向或风格变化';
    get('decisionCoverage').textContent=day+' · 偏多 '+counts.long+'　偏空 '+counts.short+'　观望 '+counts.wait+
      '　开仓条件已满足 '+counts.ready+'　·　当日已核 '+counts.known+'/'+items.length+'，相邻收盘可比 '+counts.paired+'/'+items.length;
  }
  function field(name,value,cls=''){
    const node=el('span',cls,value);
    node.dataset.label=name;
    return node;
  }
  function tailCell(r,key,label){
    return field(label,F.tailText(r,key),r[key]?.[0]>=F.tailCut?'sa-hot':'');
  }
  function stages(items,day,dir){
    const list=get('stageList'), opened=new Set([...list.querySelectorAll('details[open]')].map(d=>d.id));
    const prev=F.previous(day);
    list.replaceChildren();
    get('stageCoverage').textContent=(prev||'—')+' → '+day+' · '+items.length+' 个品种';
    for(const item of items){
      const {r,model,oldModel,v,before}=item;
      const row=el('details','sa-stage'), summary=el('summary','sa-grid');
      row.id='stage-'+r.id;
      row.open=opened.has(row.id);
      const age=runLength(day,r.id,x=>{
        const scores=F.values(x,dir);
        return scores.every(Number.isFinite)?D.phase(scores):null;
      });
      const direction=(item.modelTurn?D.direction(oldModel)+' → ':'')+D.direction(model);
      summary.append(field('品种',r.name,'sa-market'),field('模型方向',direction,item.modelTurn?'sa-focus':''),
        field('前收盘风格',item.ok?D.phase(before):'不可比','sa-prior'),
        field('当前风格',D.phase(v),item.event?'sa-focus':''),field('连续收盘',age?age+' 期':'待核'),
        tailCell(r,'up','上行尾部'),tailCell(r,'down','下行尾部'));
      const panel=el('div','sa-detail');
      panel.append(get('stageDetail').content.cloneNode(true));
      describeStage(item,day,dir,panel);
      row.append(summary,panel);
      list.append(row);
    }
  }

  // The point is always plotted at the observation. Only the text is displaced.
  function scatter(host,rows,side,isTail){
    const width=host.clientWidth;
    if(!width)return;
    const height=width<450?302:278, left=37, right=width-15, bottom=height-46, top=24;
    const points=[], absent=[];
    for(const r of rows){
      const [carry,value,mom]=F.values(r,side);
      const [x,y]=isTail?[carry,r[side===1?'down':'up']?.[0]]:[value,mom];
      if(Number.isFinite(x)&&Number.isFinite(y))points.push({r,x,y});
      else absent.push(r.name);
    }
    const xCut=isTail?factors[0].cut:factors[1].cut, yCut=isTail?F.tailCut:factors[2].cut;
    const xMax=isTail?100:Math.ceil(Math.max(40,...points.map(p=>Math.abs(p.x)))/20)*20;
    const yMax=isTail?Math.ceil(Math.max(1.6,...points.map(p=>p.y))):Math.max(8,...points.map(p=>Math.abs(p.y)));
    const yMin=isTail?0:-yMax;
    const X=n=>left+(n+xMax)/(2*xMax)*(right-left), Y=n=>bottom-(n-yMin)/(yMax-yMin)*(bottom-top);
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    function add(name,attrs,text,parent=svg){
      const child=document.createElementNS(svg.namespaceURI,name);
      for(const [k,v] of Object.entries(attrs))child.setAttribute(k,v);
      if(text!=null)child.textContent=text;
      parent.append(child);
      return child;
    }
    svg.setAttribute('viewBox',[0,0,width,height].join(' '));
    svg.setAttribute('role','group');
    const axis=isTail?'Carry (signed rank)':'Value (log points)';
    const vertical=isTail?(side===1?'Downside':'Upside')+' tail (×)':'Momentum (votes)';
    svg.setAttribute('aria-label',axis+' × '+vertical);
    const label=(x,y,t,anchor='middle')=>add('text',{x,y,'text-anchor':anchor},t);
    const line=(x1,y1,x2,y2,stroke='#cfdeed',dash='')=>add('line',{x1,y1,x2,y2,stroke,'stroke-dasharray':dash||'none'});
    function zone(x,y,w,h,fill){add('rect',{x,y,width:w,height:h,fill});}
    zone(left,top,right-left,bottom-top,'#f4f9fe');
    if(isTail){
      zone(left,top,right-left,Y(yCut)-top,'#ffefe3');
      zone(X(xCut),Y(yCut),right-X(xCut),bottom-Y(yCut),'#dff4ef');
    }else{
      zone(X(xCut),top,right-X(xCut),Y(yCut)-top,'#dff4ef');
      zone(left,Y(-yCut),X(-xCut)-left,bottom-Y(-yCut),'#ffefe3');
    }
    label(left,13,vertical,'start');
    label(right,13,(side===1?'Long':'Short')+' · '+points.length+'/'+rows.length,'end');
    label((left+right)/2,height-6,axis);
    for(const k of [-xMax,-xCut,0,xCut,xMax]){
      const cut=Math.abs(k)===xCut;
      line(X(k),top,X(k),bottom,cut?'#7ba2bf':'#bfd2e1',cut?'4 3':'');
      label(X(k),bottom+17,k);
    }
    for(const k of isTail?[0,yCut,yMax]:[yMin,-yCut,0,yCut,yMax]){
      const cut=Math.abs(k)===yCut;
      line(left,Y(k),right,Y(k),cut?'#7ba2bf':'#bfd2e1',cut?'4 3':'');
      label(left-6,Y(k)+4,k,'end');
    }
    const reserved=points.map(p=>[X(p.x),Y(p.y),5,5]);
    const fits=(cx,cy,w)=>cx-w>=left&&cx+w<=right&&cy-7>=top&&cy+7<=bottom&&
      !reserved.some(([px,py,pw,ph])=>Math.abs(cx-px)<w+pw+1&&Math.abs(cy-py)<7+ph);
    const note=el('div','sa-note'), idle=absent.length?'缺坐标 · '+absent.join('、'):'全部品种坐标齐全';
    note.textContent=idle;
    for(const {r,x,y} of points){
      const px=X(x),py=Y(y),w=r.symbol.length*3.6+3;
      let cx,cy,dist=Infinity;
      for(let dy=-150;dy<=150;dy+=15)for(let dx=0;dx<width;dx+=7){
        if(Math.hypot(dx,dy)>dist)break;
        for(const sign of [1,-1]){
          const tx=px+sign*dx,ty=py+dy;
          if(fits(tx,ty,w)){cx=tx;cy=ty;dist=Math.hypot(dx,dy);break;}
        }
      }
      const desc=r.name+' · '+r.symbol+'　'+(isTail?'Carry '+fmt(x)+' · '+ratio(y):'Value '+fmt(x)+' · Momentum '+fmt(y));
      const group=add('a',{href:'#holding-'+r.id,'aria-label':desc,'data-market':r.id});
      add('title',{},desc,group);
      if(cx!==undefined){
        reserved.push([cx,cy,w,7]);
        add('line',{x1:px,y1:py,x2:cx,y2:cy,stroke:'#90adc6'},null,group);
        add('text',{x:cx,y:cy+4,'text-anchor':'middle'},r.symbol,group);
      }
      const color=isTail?(y>=yCut?'#bf5814':'#1672b2'):x>=xCut&&y>=yCut?'#007863':x<=-xCut&&y<=-yCut?'#bf5814':'#1672b2';
      add('circle',{cx:px,cy:py,r:4.5,fill:color,stroke:'#fff'},null,group);
      for(const e of ['mouseenter','focus'])group.addEventListener(e,()=>{note.textContent=desc;});
      for(const e of ['mouseleave','blur'])group.addEventListener(e,()=>{note.textContent=idle;});
    }
    host.replaceChildren(svg,note);
  }
  function drawHoldings(){
    const rows=F.rows(date.value),side=Number(get('holdingSide').value);
    scatter(get('holdingVM'),rows,side,false);
    scatter(get('holdingCT'),rows,side,true);
  }
  let lastWidth=0;
  const chartObserver=new ResizeObserver(([entry])=>{
    if(entry.contentRect.width===lastWidth)return;
    lastWidth=entry.contentRect.width;
    drawHoldings();
  });
  chartObserver.observe(get('holdingVM'));

  function holdingCheck(){
    const pos=Number(get('holdingSide').value), tail=pos===1?'down':'up';
    const rows=F.rows(date.value),list=get('holdingList');
    const wing=pos===1?'下行':'上行';
    get('holdingWing').textContent=pos===1?'Downside Tail':'Upside Tail';
    list.replaceChildren();
    let againstCount=0,hot=0,known=0;
    for(const r of rows){
      const v=F.values(r,1), support=[], against=[], missing=[];
      for(const [i,f] of factors.entries()){
        const strength=D.level(v[i],i);
        if(strength===pos)support.push(f.name+' '+fmt(v[i]));
        if(strength===-pos)against.push(f.name+' '+fmt(v[i]));
        if(strength===null)missing.push(f.name);
      }
      if(against.length)againstCount++;
      if(Number.isFinite(r[tail]?.[0])){
        known++;
        if(r[tail][0]>=F.tailCut)hot++;
      }else missing.push(wing+'尾部');
      const row=el('div','sa-grid sa-check'),name=field('品种','', 'sa-market');
      row.id='holding-'+r.id;
      name.append(link(r.name+' · '+r.symbol,'#stage-'+r.id));
      const empty=v.some(Number.isFinite)?'无已达标项':'待核';
      row.append(name,field('支持项',support.join(' · ')||empty,support.length?'sa-help':'sa-prior'),
        field('反向项',against.join(' · ')||empty,against.length?'sa-hot':'sa-prior'),
        tailCell(r,tail,wing+'尾部'),field('待核项',missing.join(' · ')||'—','sa-prior'));
      list.append(row);
    }
    get('holdingRead').textContent=date.value+' · '+(pos===1?'多单':'空单')+'视角　'+rows.length+' 个品种中，'+againstCount+
      ' 个至少有一项反向证据。'+wing+'尾部增强 '+hot+' / '+known+' 个可比品种。';
    drawHoldings();
  }
  function render(){
    const day=date.value, dir=1, prev=F.previous(day);
    const items=F.rows(day).map(r=>{
      const old=F.find(prev,r.id), model=D.model(day,r),oldModel=F.adjacent(r,prev)?D.model(prev,old):null;
      return {...D.compare(r,old,prev),model,oldModel,modelTurn:!!(model&&oldModel&&model.side!==oldModel.side)};
    });
    decisionRows(items,day,prev);holdingCheck();
    const weight=o=>D.changePriority(o)>0?2:o.tails.length?1:0;
    items.sort((a,b)=>{
      if(priority.checked && weight(a)!==weight(b))return weight(b)-weight(a);
      const av=a.v[column],bv=b.v[column];
      if(Number.isFinite(av)!==Number.isFinite(bv))return Number.isFinite(av)?-1:1;
      return Number.isFinite(av)?order*(av-bv):0;
    });
    for(const [i,h] of headerButtons.entries()){
      h.parentElement.setAttribute('aria-sort',i===column?(order<0?'descending':'ascending'):'none');
      h.querySelector('span').textContent=i===column?(order<0?'↓':'↑'):'↕';
    }
    const tailOnly=items.filter(i=>!i.event && i.tails.length).length;
    get('sbSignGuide').textContent='固定口径：Carry 正为近月升水、负为近月贴水；Value 正为现价相对五年价格锚偏低、负为偏贵；Momentum 正为趋势看涨、负为看跌。箭头比较相邻收盘。';
    const ready=r=>Number.isFinite(r.close)&&r.close>0&&Number.isFinite(r.votes);
    const confirmed=Object.keys(window.marketStyleObservations.rows).sort().reverse().find(d=>F.rows(d).some(ready));
    const batch=F.rows(confirmed);
    get('sbDateLine').textContent='最新确认收盘 '+(confirmed||'待核')+' · '+batch.filter(ready).length+'/'+(batch.length||items.length)+' 个品种有收盘和动量｜所选 '+day+'：三项风格齐全 '+items.filter(i=>i.v.every(Number.isFinite)).length+'/'+items.length;
    get('sbSummary').textContent=(prev && F.rows(prev).length?prev.slice(5)+' → '+day.slice(5):'首个可见收盘')+
      '　风格变化 '+items.filter(i=>i.event).length+' 个 · 仅观察到尾部变化 '+tailOnly+' 个 · 三项连续可比 '+items.filter(i=>i.complete).length+'/'+items.length;
    stages(items,day,dir);
    const rows=get('sbRows'), cards=get('sbCards'), range=Math.max(40,...items.map(i=>Math.abs(i.v[1] || 0)));
    rows.replaceChildren();cards.replaceChildren();
    for(const item of items){
      const tr=document.createElement('tr');tr.dataset.market=item.r.id;
      const name=selectFrom(item.r.id,'stage');name.textContent=item.r.name;tr.insertCell().append(name);
      const phase=tr.insertCell();phase.className='stage-cell';
      const now=D.phase(item.v);
      if(item.complete){
        const yesterday=D.phase(item.before);
        if(now!==yesterday)phase.append(el('small','',yesterday+' → '),el('b','',now));
        else phase.append(el('b','',now),el('small','','延续'));
      }else phase.append(el('b','',now),el('small','','前后组合待核'));
      tr.classList.toggle('stage-selected',item.r.id===choice.value);
      for(const [i,v] of item.v.entries())strength(tr.insertCell(),v,i,[100,range,8][i],item.ok?item.before[i]:null,item.r);
      const change=tr.insertCell();change.className='sb-event';
      if(item.modelTurn)change.append(el('strong','','模型转向 '+D.direction(item.oldModel)+' → '+D.direction(item.model)));
      if(item.event)change.append(el('strong','',item.event));
      if(item.event && item.complete)change.append(el('small','sb-path',D.phase(item.before)+' → '+D.phase(item.v)));
      if(item.evidence.length)change.append(el('small','',item.evidence.join('；')));
      if(item.tails.length)change.append(el('small','sb-tail',item.tails.join('；')));
      if(item.tails.length && !item.event && !item.complete)change.append(el('small','','三风格部分可比'));
      if(!item.modelTurn && !item.event && !item.tails.length)change.textContent=item.complete?'延续':item.ok?'部分可比':'无相邻收盘';
      if(item.event && !item.complete)change.append(el('small','','仅列可比项'));
      if(D.changePriority(item)>0)tr.classList.add('sb-changed');
      rows.append(tr);cards.append(card(item,day,dir));
    }
  }
  for(const [i,b] of headerButtons.entries())b.onclick=()=>{order=column===i?-order:-1;column=i;render();};
  get('holdingSide').onchange=holdingCheck;
  priority.onchange=render;
  for(const c of [date,choice,wing])c.addEventListener('change',()=>{
    const address=new URL(location.href);
    if(c===date || address.searchParams.has('styleDate'))address.searchParams.set('styleDate',date.value);
    address.searchParams.delete('styleSide');address.searchParams.set('id',choice.value);address.searchParams.set('wing',wing.querySelector(':checked').value);
    history.replaceState(null,'',address);
    render();
  });
  render();
  if(location.hash.startsWith('#card-'))document.getElementById(location.hash.slice(1))?.scrollIntoView();
})();
