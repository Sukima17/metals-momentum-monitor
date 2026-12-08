(() => {
  const F=window.StyleFactors;
  if(!F)return;
  const {factors,fmt}=F;
  const names=[['Carry 利空','Carry 利多'],['Value 偏贵','Value 偏低'],['Momentum 向下','Momentum 向上']];
  function level(v,i){return !Number.isFinite(v)?null:v>=factors[i].cut?1:v<=-factors[i].cut?-1:0;}
  function tags(v){return v.flatMap((n,i)=>{const s=level(n,i);return s?[names[i][s>0?1:0]]:[];});}
  function phase(v){
    const joined=tags(v).join(' · ');
    if(v.every(Number.isFinite))return joined||'三项中性';
    if(v.some(Number.isFinite))return (joined||'已知项中性')+'（部分可判）';
    return '三项待核';
  }
  function compare(r,old,prev){
    const result=F.compare(r,old,prev,1),added=[],removed=[],evidence=[];
    for(const [i,f] of factors.entries()){
      const a=level(result.before[i],i),b=level(result.v[i],i);
      if(!result.ok || a===null || b===null || a===b)continue;
      if(a)removed.push(names[i][a>0?1:0]);
      if(b)added.push(names[i][b>0?1:0]);
      const cuts=[-f.cut,f.cut].filter(c=>c<0?(result.before[i]<=c)!==(result.v[i]<=c):(result.before[i]>=c)!==(result.v[i]>=c));
      evidence.push(f.name+' '+fmt(result.before[i])+' → '+fmt(result.v[i])+'（跨过 '+cuts.map(fmt).join('、')+'）');
    }
    const event=removed.length&&added.length&&result.complete?'切换 '+removed.join('、')+' → '+added.join('、'):
      [removed.length?'退出 '+removed.join('、'):'',added.length?'新增 '+added.join('、'):''].filter(Boolean).join('，');
    return {...result,event,evidence};
  }
  function model(day,r){
    const m=window.styleModelCloses?.[day]?.[r?.id];
    return m && Number.isFinite(r?.close) && m.close===r.close?m:null;
  }
  const direction=m=>!m?'待核':m.side===1?'偏多':m.side===-1?'偏空':'观望';
  const gate=m=>!m?'待核':m.ready?'已满足':'未满足';
  function strongestOpposite(m,v){
    if(!m?.side)return null;
    return v.flatMap((value,i)=>Number.isFinite(value)&&m.side*value<0?
      [{i,value,strength:Math.abs(value)/factors[i].cut}]:[]).sort((a,b)=>b.strength-a.strength)[0] || null;
  }
  function counter(m,v){
    if(!m)return '模型方向待核';
    if(!m.side)return m.blocks.find(reason=>/反向|相反/.test(reason)) || m.blocks[1] || m.blocks[0] || m.action;
    const x=strongestOpposite(m,v);
    const gap=v.some(x=>!Number.isFinite(x))?'（部分可比）':'';
    if(!x)return '可用风格中无反向读数'+gap;
    return names[x.i][x.value>0?1:0]+' '+fmt(x.value)+(x.strength<1?'（未达门槛）':'')+gap;
  }
  function changePriority(item){
    if(item.modelTurn && item.event)return 3;
    if(item.modelTurn)return 2;
    return item.event?1:0;
  }
  window.StyleDecision={phase,compare,level,model,direction,gate,counter,strongestOpposite,changePriority};
})();
