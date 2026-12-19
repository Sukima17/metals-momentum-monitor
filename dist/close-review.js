/* One reader, no data feed, trades, ranking or storage writes. */
(function(){
  const esc = x=>String(x??'—').replace(/[&<>"']/g,c=>'&#'+c.charCodeAt(0)+';');
  const num = x=>Number.isFinite(x)?x.toLocaleString('zh-CN',{maximumFractionDigits:2}):'—';
  const pct = x=>Number.isFinite(x)?num(100*x)+'%':'—';
  const sum = arr=>arr.reduce((x,y)=>x+y,0);
  const mean = arr=>sum(arr)/arr.length;
  function quality(a){
    const bars=a.daily_candles?.slice(-21),b=bars?.at(-1);
    if(!b||bars.length<21||b.date!==a.daily_date||b.close!==a.daily_close||
       bars.some((v,i)=>i&&v.date<=bars[i-1].date||!(v.low>0&&v.low<=Math.min(v.open,v.close)&&Math.max(v.open,v.close)<=v.high)))return null;
    const prev=bars.slice(0,-1),span=b.high-b.low;
    const highs=Math.max(...prev.map(x=>x.high)),lows=Math.min(...prev.map(x=>x.low));
    const diffs=prev.map((x,i)=>Math.abs(bars[i+1].close-x.close));
    const tr=prev.map((x,i)=>Math.max(bars[i+1].high,x.close)-Math.min(bars[i+1].low,x.close));
    const eff=sum(diffs)?Math.abs(b.close-prev[0].close)/sum(diffs):0;
    const amp=Math.max(b.high-prev.at(-1).close,prev.at(-1).close-b.low);
    const shock=amp>=.05*prev.at(-1).close||amp>=2*mean(tr.slice(-15,-1))&&amp>0;
    const regime=shock?'极端冲击':eff<.3?'震荡':mean(tr.slice(-5))>=1.25*mean(tr)?'加速趋势':'平稳趋势';
    const state=b.close>highs?'收盘突破':b.close<lows?'收盘跌破':b.high>highs?'上破收回':b.low<lows?'下破收回':'区间内';
    return {eff,regime,state,highs,lows,body:span?Math.abs(b.open-b.close)/span:null,
      upper:span?(b.high-Math.max(b.open,b.close))/span:null,lower:span?(Math.min(b.open,b.close)-b.low)/span:null};
  }
  function digest(data,day){
    const book=data.paper_trading,rows=[], all=new Map(data.assets.map(a=>[a.symbol,a]));
    if(!day||day!==book?.book_day||book.phase!=='continuous_main')return null;
    const process=(list,label,solo)=>{
      for(const pos of list||[]){
        const a=all.get(pos.symbol);
        const plan=solo?DecisionDates.soloPlan(pos,book,day):null;
        const t=solo?plan.target:DecisionDates.target(pos.frozen_plan,book,day);
        if(!Number.isInteger(t)||!Number.isInteger(pos.signed_lots)||a?.daily_date!==day||
          !(a.daily_close>0&&a.tick>0&&a.multiplier>0))continue;
        const n=Math.abs(t-pos.signed_lots);
        rows.push({label,s:a.symbol,n,stop:plan?.stop||pos.frozen_plan?.stop_exit,
          fee:n*a.daily_close*a.multiplier*.00012,slip:n*a.multiplier*a.tick});
      }
    };
    process(book.positions,'原盘');
    for(const [key,label] of [['overview_method_v1','适配盘'],['overview_four_v1','共识盘']]){
      const child=book.selective_challengers?.[key];
      if(child?.book_day===day)process(child.positions,label);
    }
    process(book.individual_forced?.accounts,'进攻盘',true);
    const changed=rows.filter(x=>x.n>0),slip=sum(rows.map(x=>x.slip)),fee=sum(rows.map(x=>x.fee));
    return {total:rows.length,changes:changed.length,stops:[...new Set(rows.filter(x=>x.stop).map(x=>all.get(x.s).name))],
      lots:sum(rows.map(x=>x.n)),amounts:[1,2,3].map(k=>fee+slip*k),
      labels:['原盘','适配盘','共识盘','进攻盘'].map(k=>k+' '+changed.filter(x=>x.label===k).length+' 项').join(' · ')};
  }
  function costs(data,d){
    const z=digest(data,d);
    if(!z||z.total!==59)return '<p>同日冻结依据 '+(z?.total||0)+'/59，未汇总下期变动与费用。</p>';
    return '<div class="cr-cost"><b>下期拟变动 '+z.changes+' 项</b>　'+z.labels+
      (z.stops.length?'　<span>止损优先：'+esc(z.stops.join('、'))+'</span>':'')+
      '<p>按收盘参考价测算 '+z.lots+' 手变动，每侧万 1.2，加 1 / 2 / 3 跳滑点：<b>'+
      z.amounts.map(num).join(' / ')+' 元</b>。合计各账户单边手数，反手计两边。计划非成交，未扣账。</p></div>';
  }
  function metrics(entries){
    return '<div class="cr-facts">'+entries.map(([label,v])=>'<div><small>'+esc(label)+'</small><strong>'+esc(v)+'</strong></div>').join('')+'</div>';
  }
  let check, pending;
  function verified(a){
    const r=check?.rows?.[a.symbol];
    if(!r||check.day!==a.daily_date||r.close!==a.daily_close)return null;
    const series=check.tape?.[a.symbol];
    if(!series||a.daily_candles.slice(-21).some(b=>{
      const p=series[b.date];return p&&[b.open,b.high,b.low,b.close].some((v,i)=>v!==p[i+1]);
    }))return null;
    return r;
  }
  function review(x){
    const links=(x.roll||[]).map(t=>esc(t[0])+'　'+esc(t[1])+' → '+esc(t[2])+
      '，同日开盘 '+num(t[3])+' / '+num(t[4])).join('；');
    const affected=(x.affected||[]).map(esc).join('、');
    const shift=Number.isFinite(x.adj)?(links?links+'。20 日收益：主连 '+num(x.raw)+'% → 剔除跳价 '+
      num(x.adj)+'%'+(x.raw*x.adj<0?'（方向改变）':'')+'。'+(affected?'数值有变化：'+affected+'。':'')+
      '按换月日旧月开盘 / 新月开盘衔接，仅比较指标。':'近 20 日未识别到换月。')+
      (x.match?' · '+esc(x.match):''):'待核：'+esc(x.why?.adj||'缺同日两腿');
    const details=[['vwap','当日'],['week','本周'],['avwap','突破后']].filter(([k])=>x.why?.[k])
      .map(([k,name])=>name+'：'+esc(x.why[k])).join('；');
    const reference=!Number.isFinite(x.vwap)&&Number.isFinite(x.contract_vwap)
      ?'<p class="cr-shift"><b>上期所分月参考 · '+esc(x.active)+'　'+num(x.contract_vwap)+'</b>　分月与主连相差 '+
        num(Math.abs(x.contract_volume-x.main_volume))+' 手，不计入已核日均价。</p>':'';
    const volumeDays=Object.keys(x.contract_volume_days||{});
    return '<p class="cr-shift"><b>换月核对</b>　'+shift+'</p>'+
      metrics([['主连对应月 · 观察',x.active],['当日均价',num(x.vwap)],['本周均价',num(x.week)],
        ['突破后均价'+(x.avwap?' · '+x.anchor:''),num(x.avwap)]])+
      reference+(details?'<p class="cr-missing">'+details+'</p>':'')+
      (volumeDays.length?'<small>历史分月与主连量有差异（'+esc(volumeDays.join('、'))+'），均价使用同一分月的成交额和成交量。</small><br>':'')+
      '<small>均价 = 同一分月成交额 ÷ 成交手数 ÷ 乘数。突破后从确认次日起算，跨月不拼接。 <a href="data-health.html">全部品种覆盖与缺项 →</a></small>';
  }
  function view(a,archive=false){
    const ed=window.CloseEdition, row=ed?.rows[a.symbol],q=quality(a);
    const x=archive||ed?.day===a.daily_date&&row?.close===a.daily_close?row:null;
    if(!archive&&!q)return '<p>缺同日或完整日线，暂不生成解读。</p>';
    const fact=archive?'':metrics([['主连环境',q.regime],['20 日位置',q.state],['趋势效率',pct(q.eff)],['实体 / 上影 / 下影',[q.body,q.upper,q.lower].map(pct).join(' / ')]]);
    const dynamic=q?'<p><b>日线摘要 · 规则生成</b>　'+esc(a.name)+'收于 '+num(a.daily_close)+'，'+q.state+'。前 20 日区间 '+num(q.lows)+' 至 '+num(q.highs)+'。'+
      (q.regime==='极端冲击'?'先核对是否换月，不能直接当作同月涨跌。':'趋势效率按净位移 / 每日绝对变动之和计算。')+'</p>':'';
    const text=x?'<div class="cr-note"><b>AI 收盘解读 · '+esc(x.title)+'</b><p>'+esc(x.note)+'</p><p><b>下一收盘</b>　'+esc(x.next)+'</p></div>':dynamic;
    const obs=archive?x:verified(a)||x;
    return fact+text+(obs?review(obs):'<p>同日均价和换月凭据未核齐，不沿用旧值。</p>');
  }
  function render(data,selected){
    const el=document.getElementById('closeReview');if(!el||!data.assets?.length)return;
    const day=DecisionDates.expected(),all=data.assets,ed=window.CloseEdition;
    const count=all.filter(x=>x.daily_date===day&&quality(x)).length;
    const opt=el.querySelector('select'),before=selected||opt?.value;
    const items=all.map(a=>'<option value="'+esc(a.id)+'">'+esc(a.name)+'</option>').join('');
    const same=day&&day===ed?.day&&count===20;
    el.innerHTML='<summary>收盘复核　<span>'+esc(day)+' · '+count+'/'+all.length+' 最新日线</span>　<small>K 线质量 / '+(same?'AI 解读':'日线摘要')+' / 成本压力</small></summary>'+
      '<div class="cr-content"><label>查看品种 <select>'+items+'</select></label><span id="crDate"></span><div id="crStory"></div>'+costs(data,day)+
      '<small>主连模拟 · 分月执行未切换。复核仅供观察，不参与投票或调仓。</small></div>';
    const picker=el.querySelector('select');
    if(all.some(a=>a.id===before))picker.value=before;
    function show(){
      const a=all.find(a=>a.id===picker.value);if(!a)return;
      const current=a.daily_date===day&&!!quality(a);
      el.querySelector('#crDate').textContent=(a.daily_date||'日期待核')+(current?' · 已确认':' · 非最新，仅回看');
      el.querySelector('#crStory').innerHTML=view(a)+(!same&&ed?.rows[a.symbol]&&a.daily_date!==ed.day?
        '<details><summary>历史 AI 稿与均价 · '+esc(ed.day)+'</summary>'+view(a,true)+'</details>':'');
    }
    picker.onchange=show;show();
    function load(){
      if(!el.open||check?.day===day||typeof fetch!=='function')return;
      if(!pending)pending=fetch('site-audit.json?close='+encodeURIComponent(day),{cache:'no-store'})
        .then(r=>r.ok?r.json():null).then(packet=>{
          if(packet?.close_review?.day===packet?.expected&&packet?.close_review?.version===1)check=packet.close_review;
        }).catch(()=>{}).finally(()=>{pending=null});
      pending.then(()=>{if(picker.isConnected)show()});
    }
    el.ontoggle=load;load();
  }
  window.CloseReview={render,digest,quality};
})();
