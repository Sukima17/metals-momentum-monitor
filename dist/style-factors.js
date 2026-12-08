(() => {
  const data = window.marketStyleObservations;
  if (!data) return;
  const dates = Object.keys(data.rows).sort();
  const finite = Number.isFinite;
  const factors = [
    {name:'Carry', label:'有符号月差分位', unit:'分位', cut:75, missing:'有效分月收盘或月差分位',
      read:r=>finite(r?.spread) && finite(r?.rank) ? Math.sign(r.spread)*r.rank : null},
    {name:'Value', label:'估值偏离', unit:'对数百分点', cut:20, missing:'五年价格锚', read:r=>r?.value},
    {name:'Momentum', label:'趋势净票', unit:'票', cut:4, missing:'CTA 趋势净票', read:r=>r?.votes}
  ];
  const tailCut=1.2;
  const rows=(day)=>data.rows[day] || [];
  const find=(day,id)=>rows(day).find(r=>r.id===id);
  const previous=(day)=>data.priorDays?.[day] ?? dates[dates.indexOf(day)-1];
  const adjacent=(r,d)=>!!r && !!d && (!Object.hasOwn(r,'prior') || r.prior===d);
  const fmt=(v)=>finite(v) ? (v>0?'+':'')+Number(v.toFixed(3)).toString() : '—';
  const ratio=v=>finite(v)?Number(v.toFixed(4)).toString()+' 倍':'待读数';
  function priceLabel(r){
    if(finite(r.close))return '日线已确认';
    if(finite(r.observed1500))return '15:00 观测 · 待日线确认';
    return Object.hasOwn(r,'close')?'当日价格待补':'价格未归档';
  }
  function tailGap(r){
    if(finite(r.observed1500)&&!finite(r.close))return '待日线确认';
    if(r.close===null)return '待当日收盘价';
    return ({shortHistory:'历史不足 720 日',incompleteBars:'历史开收盘价不全',
      zeroThreshold:'历史波幅基准为零',fewEvents:'该方向基准样本不足'})[r.tailGap] || '尾部历史样本待核';
  }
  const tailText=(r,key)=>finite(r[key]?.[0])?ratio(r[key][0]):tailGap(r);
  function tailCrossing(before,now){
    if(!finite(before)||!finite(now)||(before>=tailCut)===(now>=tailCut))return '';
    return now>=tailCut?'升至增强线（1.20 倍）或以上':'回落到增强线（1.20 倍）以下';
  }
  const values=(r,dir)=>factors.map(f=>{const v=f.read(r);return finite(v)?dir*v:null;});
  const names=(items)=>items.map(f=>f.name).join(' + ');
  const active=v=>factors.filter((f,i)=>finite(v[i]) && v[i]>=f.cut);
  function describe(v) {
    const known=names(active(v));
    if(v.every(finite)) return known || '三项均未达标';
    return known ? known+'（部分可判）' : '数据不全';
  }
  function compare(r,old,prev,dir) {
    const v=values(r,dir), before=values(old,dir);
    const ok=!!old && adjacent(r,prev);
    const entered=[], left=[], evidence=[], tails=[];
    const complete=ok && [...v,...before].every(finite);
    for(const [i,f] of factors.entries()){
      if(!ok || !finite(v[i]) || !finite(before[i]) || (v[i]>=f.cut)===(before[i]>=f.cut)) continue;
      const up=v[i]>=f.cut;
      (up?entered:left).push(f);
      evidence.push(f.name+' '+fmt(before[i])+' → '+fmt(v[i])+'，'+(up?'上穿':'下穿')+' '+fmt(f.cut)+' '+f.unit);
    }
    for(const [key,name] of [['up','上行'],['down','下行']]){
      const a=old?.[key]?.[0], b=r[key]?.[0];
      const crossing=ok && tailCrossing(a,b);
      if(crossing)tails.push(name+'尾部'+crossing+'：'+ratio(a)+' → '+ratio(b));
    }
    let event='';
    if(entered.length && left.length && complete){
      const kept=active(v).filter(f=>!entered.includes(f));
      event='切换 '+names(left)+' → '+names(entered)+(kept.length?'，保留 '+names(kept):'');
    }else event=[left.length?'退出 '+names(left):'',entered.length?'新增 '+names(entered):''].filter(Boolean).join('，');
    return {r,v,before,entered,left,evidence,tails,event,complete,ok};
  }
  function tailName(carryStrong,tailStrong,wing){
    const label=wing==='up'?'上行':'下行';
    if(tailStrong)return carryStrong?'多头 Carry 与'+label+'尾部兼具':'仅'+label+'尾部增强';
    return carryStrong?'仅多头 Carry 达标':'多头 Carry 与'+label+'尾部均未达标';
  }
  function tailPhase(r,dir,wing){
    const x=values(r,dir)[0], y=r?.[wing]?.[0];
    return finite(x) && finite(y)?tailName(x>=factors[0].cut,y>=tailCut,wing):null;
  }
  function drift(a,b,cut){
    if(!finite(a)||!finite(b))return {arrow:'',text:'缺少可比读数'};
    if(a===b)return {arrow:'→',text:'持平'};
    if(a<cut && b>=cut)return {arrow:'↑',text:'上穿门槛'};
    if(a>=cut && b<cut)return {arrow:'↓',text:'下穿门槛'};
    if(b>a)return {arrow:'↑',text:b>=cut?'达标后走强':'向上接近门槛'};
    return {arrow:'↓',text:b>=cut?'达标但向门槛回落':'继续低于门槛，差距扩大'};
  }
  const params=new URLSearchParams(location.search);
  function controls(date) {
    for(const d of dates.slice().reverse()) date.add(new Option(d,d));
    date.value=dates.includes(params.get('styleDate'))?params.get('styleDate'):data.date;
  }
  function url(path,day,dir,id,hash) {
    const q=new URLSearchParams({styleDate:day});
    if(id) q.set('id',id);
    return path+'?'+q.toString()+(hash?'#'+hash:'');
  }
  function el(tag,cls,text) {
    const n=document.createElement(tag); if(cls)n.className=cls;
    if(text!=null)n.textContent=text;return n;
  }
  window.StyleFactors={data,dates,factors,tailCut,rows,find,previous,adjacent,fmt,ratio,priceLabel,tailGap,tailText,tailCrossing,values,active,describe,compare,tailName,tailPhase,drift,controls,url,el,params};
})();
