// Keep model codes stable. Translate only display text, with context for "Short" and "Long".
const CtaLabels=(()=>{
  const metals={
    'Copper':'铜','Aluminium':'铝','Lead':'铅','Zinc':'锌','Nickel':'镍','Tin':'锡','Lithium carbonate':'碳酸锂',
    'Alumina':'氧化铝','Gold':'黄金','Silver':'白银','Platinum':'铂','Palladium':'钯','Steel rebar':'螺纹钢',
    'Hot-rolled coil':'热卷','US Midwest HRC':'美国中西部热卷','Stainless steel':'不锈钢','Iron ore':'铁矿石',
    'Coke':'焦炭','Coking coal':'焦煤','Ferrosilicon':'硅铁','Silicomanganese':'锰硅'
  };
  const venues={SHFE:'上期所',DCE:'大商所',GFEX:'广期所',CZCE:'郑商所',LME:'伦敦金属交易所',COMEX:'纽约商品交易所',NYMEX:'纽约商业交易所',SGX:'新交所'};
  const units={'CNY/t':'元/吨','CNY/g':'元/克','CNY/kg':'元/千克','USD/t':'美元/吨','USD/lb':'美元/磅',
    'US cents/lb':'美分/磅','US cents/troy oz':'美分/金衡盎司','USD/troy oz':'美元/金衡盎司','USD/short ton':'美元/短吨'};
  const names={
    'Trend stages & age':'趋势阶段与持续期','Reversal watch':'三级反转预警','Cross-market':'内外盘分歧','Market breadth':'市场宽度',
    'Trend stages & duration':'趋势阶段与持续期','Cross-market divergence':'内外盘分歧',
    'Recent changes · 20 closes':'近 20 期信号变化','One vote per underlying':'每个品种计一票',
    'Long':'偏多','Short':'偏空','Neutral':'中性','Transition':'过渡','Countertrend':'短期逆向',
    'Cooling':'减速','New trend':'新趋势','In progress':'趋势已开始','Aligned':'短中长期同向','Building':'形成中',
    'Trend flip':'趋势翻向','S + M risk':'短中期逆向','Short risk':'短期持续逆向','First break':'首次逆向',
    'Net flip':'净仓位变号','Check price':'先核价','Large move':'价格大幅变动','Opposite trend':'仓位反向',
    'Opposite':'方向相反','One neutral':'一方中性','Strength gap':'强度分歧','In line':'方向一致',
    'All':'整体','China':'内盘','Offshore':'外盘','Base metals':'基本金属','Precious metals':'贵金属','Ferrous':'黑色系',
    'Battery metals':'电池金属','Price model':'价格模型','Report anchor':'报告锚定','Weekly adjusted':'周报调整',
    'Prior trend':'原趋势','No baseline':'缺少基准','Yes':'是','No data':'暂无数据'
  };
  const headers={
    'Early warning':'一级 · 早期预警','P2 confirmation':'二级 · 反转确认','Flip watch':'三级 · 翻向预报',
    'Observed flip':'净仓已变号','Est. to zero':'过零估时','Driver':'触发线索',
    'Market':'品种','Close':'收盘','Stage':'阶段','Trend age':'方向持续期','Stage age':'阶段持续期','Trend · 20D':'近20期趋势',
    'S / M / L':'短 / 中 / 长','Trend':'趋势得分','5D Δ':'五期变化','Net':'净仓位','≥90% age':'极端持续期','Watch':'预警',
    'Close date':'收盘日期','Base':'基准方向','Upper close':'上方触发价','Lower close':'下方触发价','Replay date':'回看日期',
    'Event':'触发事件','Net flip':'净仓位变号','Pair':'内外盘组合','Common close':'共同收盘日','China trend':'内盘趋势',
    'Offshore trend':'外盘趋势','Gap · pts':'分差','Gap · 20D':'近20期分差','State / age':'状态及持续期',
    'China net':'内盘净仓位','Offshore net':'外盘净仓位','Net gap · pp':'净仓位差','Scope':'范围',
    'L / N / S':'多 / 中性 / 空','Mix':'方向占比','Net · pp':'净宽度','Underlying':'品种',
    'Venues · trend scores':'各市场趋势得分','Mean trend':'平均分','Vote':'方向'
  };
  const word=k=>names[k]||metals[k]||venues[k]||units[k]||k;
  const both=k=>word(k)===k?k:word(k)+' · '+k;
  const stack=k=>word(k)===k?k:word(k)+'<span class="p-en" lang="en">'+k+'</span>';
  return {word,both,stack,headers};
})();
const CtaPulse=(()=>{
  const {$,fmt,signed,tone}=CtaResearch;
  const {series,pairs,breadth,label}=PulseCalc;
  const {headers,both,stack}=CtaLabels;
  const pct=n=>Number.isFinite(n)?signed(n,1)+'%':'—';
  const val=(x,unit='')=>Number.isFinite(x)?'<b class="'+tone(x)+'">'+signed(x,1)+unit+'</b>':'—';
  const number=(n,d=1)=>Number.isFinite(n)?fmt(n,d):'—';
  const tip=(a,b)=>'<b>'+a+'</b><small>'+b+'</small>';
  const cn=n=>n>0?'偏多':n<0?'偏空':'中性';
  const tag=(name,cls='')=>'<span class="p-tag '+cls+'">'+stack(name)+'</span>';
  const muted=t=>'<small>'+both(t)+'</small>';
  const caption=t=>'<p class="p-copy">'+t+'</p>';
  const metric=(id,title,v,detail,active)=>{
    const a=$(id);
    a.innerHTML='<span>'+both(title)+'</span><strong>'+v+'</strong><small>'+detail+'</small>';
    if(active)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');
  };
  const showMarket=a=>'<button data-jump="'+a.symbol+'">'+stack(a.name)+'</button>'+muted(a.exchange+' · '+a.symbol);
  const dateLabel=(x,day)=>'<span class="'+(x.date===day?'':'p-lag')+'">'+x.date.slice(5)+'</span>';
  const empty=t=>'<div class="p-empty">'+t+'</div>';
  const heading=t=>'<h3 class="p-sub">'+both(t)+'</h3>';
  const age=x=>(x.left?'≥':'')+x.age;
  const phaseTag=x=>tag(x.stage,x.stage==='Cooling'||x.stage==='Countertrend'||x.stage==='Transition'?'amber':x.stage==='Aligned'?'calm':'');
  const warning=x=>x.review?tag('Check price','amber')+muted(x.event||'Large move'):x.event?tag(x.event,x.severity>1?'hot':'amber')+muted('始于 '+x.alertFrom.slice(5)):x.netTurn?tag('Net flip','purple'):'—';
  const headline=(title,body)=>'<div class="p-guide"><b>'+title+'</b><span>'+body+'</span></div>';
  const swing=x=>x.swing==null?'—':val(x.swing);
  function grid(cols,rows,cls=''){
    return '<div class="p-scroll"><table class="p-table '+cls+'"><thead><tr>'+cols.map(c=>'<th scope="col">'+headers[c]+'<span class="p-en" lang="en">'+c+'</span></th>').join('')+
      '</tr></thead><tbody>'+rows.map(cells=>'<tr>'+cells.map((v,i)=>'<td data-col="'+cols[i]+'" data-label="'+headers[cols[i]]+' · '+cols[i]+'">'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
  }
  function micro(n){
    if(!Number.isFinite(n))return '—';
    return '<span class="p-micro"><i><em style="background:'+(n>0?'var(--long)':'var(--short)')+';'+(n>0?'left':'right')+':50%;width:'+Math.min(50,Math.abs(n)/2)+'%"></em></i>'+val(n)+'</span>';
  }
  function horizons(x){
    return '<span class="p-horizon">'+x.h.map(t=>val(t)).join('<i> / </i>')+'</span>';
  }
  function spark(vals,max=100){
    const vs=vals.slice(-20);
    if(!vs.length)return '—';
    const y=n=>16-14*n/max,x=i=>96-(vs.length-1-i)*4.85;
    const path=vs.map((n,i)=> (i?'L':'M')+x(i).toFixed(2)+','+y(n).toFixed(2)).join('');
    const c=vs.at(-1)>0?'var(--long)':'var(--short)';
    return '<svg class="p-spark" viewBox="0 0 100 32" role="img" aria-label="'+vs.length+' closes, '+signed(vs[0])+' to '+signed(vs.at(-1))+'"><path d="M1 16H99" stroke="#bed5e8"/><path d="'+path+'" stroke="#356d9a" stroke-width="1.8" fill="none"/><circle cx="96" cy="'+y(vs.at(-1))+'" r="2.6" fill="'+c+'"/></svg>';
  }
  function stages(ctx){
    const {latest,markets,valid,day}=ctx;
    const filt=$('pFilter').value,sort=$('pSort').value;
    const alerts=new Map(markets.map(m=>[m.a.symbol,m.reversals.at(-1)]));
    const grades=x=>{
      const v=alerts.get(x.a.symbol);
      return [v.early&&'一级',v.confirm&&'二级',v.near&&'三级'].filter(Boolean).join(' · ');
    };
    const watchCell=x=>{
      const active=grades(x),detail=warning(x);
      if(!active)return detail;
      return '<a href="#warnings">'+active+'</a>'+(detail==='—'?'':'<br>'+detail);
    };
    const selected=latest.filter(x=>!filt||!x.missing&&({
      new:x.d&&!x.left&&x.age<=3,risk:grades(x)||x.review||x.netTurn||x.stage==='Cooling',split:x.split,old:x.d&&x.age>=20
    })[filt]);
    const rank=x=>x.missing?-1:({priority:x.score,age:x.age,extreme:x.extremeAge,strength:Math.abs(x.raw),venue:0})[sort];
    selected.sort((a,b)=>rank(b)-rank(a));
    const n=valid.filter(x=>x.d&&x.age>=20).length;
    const lag=valid.filter(x=>x.date!==day).length;
    const strong=valid.filter(x=>x.extremeAge).length;
    $('pTitle').textContent=both('Trend stages & duration');
    $('pMeta').textContent=day+' · '+selected.length+' / '+markets.length+' 个市场 · 持续期以有效收盘次数计';
    $('pLead').innerHTML=headline('连续同向至少 20 期的有 '+n+' 个市场，当前净仓位绝对值达到 90% 的有 '+strong+' 个。','阶段和持续期按各市场自身的收盘计算。'+(lag?lag+' 个市场沿用较早的收盘，日期以橙色标出。':'')+'点品种可查趋势拆分。');
    const rows=selected.map(x=>{
      if(x.missing)return [showMarket(x.a),'—',both('No data'),...Array(9).fill('—')];
      let trail=[];
      for(let p=x;p&&trail.length<20;p=p.prev)trail.unshift(p.raw);
      return [showMarket(x.a),dateLabel(x,day),tip(phaseTag(x),both(label(x.d))),
        '<b>'+age(x)+'</b>'+muted('自 '+x.start.slice(5)),x.phaseAge+'',spark(trail),horizons(x),micro(x.raw),swing(x),
        val(x.m.p,'%')+muted(x.netTurn?'Net flip':x.split?'Opposite trend':x.m.basis),x.extremeAge||'—',watchCell(x)];
    });
    $('pContent').innerHTML=rows.length?grid(['Market','Close date','Stage','Trend age','Stage age','Trend · 20D','S / M / L','Trend','5D Δ','Net','≥90% age','Watch'],rows,'p-stages'):empty('当前筛选没有匹配的品种。');
    $('pExplanation').innerHTML=caption('<b>怎样区分两种持续时间</b>　方向持续期（Trend age）记录价格方向连续保持了几个有效收盘，阶段持续期（Stage age）只计算同方向、同阶段的持续期。趋势从短中长期同向转为减速时，阶段重新计数，方向继续累计。≥ 表示已到可见历史边界。')+
      caption('短、中、长期（S / M / L）等权得到趋势得分（Trend）。五期变化（5D Δ）以五个收盘间隔前为基准。净仓位（Net）按上方选定的仓位口径计算，方向可能与趋势不同。极端持续期（≥90% age）记录净仓位在同一侧连续达到 90% 的期数。');
  }
  function cross(ctx){
    const {pairs,day}=ctx,matched=pairs.filter(x=>!x.missing),strict=matched.filter(x=>!x.proxy);
    $('pTitle').textContent=both('Cross-market divergence');
    $('pMeta').textContent='截至 '+day+' · '+matched.length+' 组 · 内盘减外盘';
    const count=kind=>strict.filter(v=>v.kind===kind).length;
    const proxy=matched.find(v=>v.proxy);
    const gap=strict.filter(x=>x.kind==='Strength gap').sort((a,b)=>Math.abs(b.delta)-Math.abs(a.delta))[0];
    $('pLead').innerHTML=headline(strict.length+' 组常规对照中，方向相反 '+count('Opposite')+' 组，强度相差至少 20 分且同向 '+count('Strength gap')+' 组。',
      (gap?'同向差异最大的是 '+gap.cn+' 与 '+gap.sym+'，内盘减外盘为 '+signed(gap.delta)+' 分。':'')+
      (proxy?'热卷是区域对照，单独标明，不计入上面的组数。':'')+' 每组使用两地都有数据的最近同一交易日。');
    const list=matched.map(v=>{
      const {x,y}=v;
      const delta=Number.isFinite(x.m.p)&&Number.isFinite(y.m.p)?x.m.p-y.m.p:null;
      return [tip(both(x.a.name),x.a.symbol+' / '+y.a.symbol+(v.proxy?' · 区域对照':'')),v.date,
        micro(x.raw)+muted(x.a.exchange),micro(y.raw)+muted(y.a.exchange),
        val(v.delta),spark(v.obs.map(e=>e.delta),200),tag(v.kind==='Aligned'?'In line':v.kind,v.kind==='Opposite'?'hot':v.kind==='Aligned'?'calm':'amber')+muted(v.age+' 个共同收盘'),
        val(x.m.p,'%'),val(y.m.p,'%'),val(delta)];
    });
    $('pContent').innerHTML=list.length?grid(['Pair','Common close','China trend','Offshore trend','Gap · pts','Gap · 20D','State / age','China net','Offshore net','Net gap · pp'],list,'p-pairs'):empty('没有可配对的内外盘收盘。选择「全部交易所」 后可查看跨市场对照。');
    $('pExplanation').innerHTML=caption('<b>如何读分歧</b>　分差（Gap）为内盘趋势减去外盘趋势。净仓位差以百分点（pp）表示。正值说明内盘相对强，即使两边都偏空也可能为正。方向相反（Opposite）要求两边越过相反的中性区间边界。一方中性（One neutral）表示只有一个市场处于中性区间。净仓位差另列，避免报告起点影响分歧判断。')+
      caption('铜分别对照 LME 和 COMEX。国内热卷与美国中西部热卷的交割地、规格和计价方式不同。各市场按交易日期对齐，收盘时刻仍有时差。'+(matched.length<pairs.length?'缺共同收盘的组合为 '+pairs.filter(x=>x.missing).map(x=>x.cn+' / '+x.sym).join('、')+'。':''));
  }

  function shareBar(c){
    const parts=[['Long',c.bull,'var(--long)'],['Neutral',c.flat,'#b3c9de'],['Short',c.bear,'var(--short)']];
    if(!c.n)return '—';
    return '<span class="p-share" aria-label="'+parts.map(p=>p[0]+' '+p[1]).join(', ')+'">'+parts.map(([k,n,cx])=>'<i title="'+k+' '+n+'" style="width:'+n*100/c.n+'%;background:'+cx+'"></i>').join('')+'</span>';
  }
  function breadthChart(hist){
    const host=$('pPlot');
    if(!host||!host.clientWidth||!hist.length)return;
    const w=host.clientWidth,small=w<550,h=small?225:260,L=40,R=w-14,T=14,B=h-29;
    const xx=i=>hist.length<2?(L+R)/2:L+(R-L)*i/(hist.length-1),yy=b=>T+(100-b)/200*(B-T);
    const series=[['All','#0b4070',x=>x.b],['China','#bd6612',x=>x.dom.b],['Offshore','#087f83',x=>x.off.b]]
      .filter(([,c,f])=>Number.isFinite(f(hist.at(-1))));
    if(series.length===2)series.pop();
    const axis=(x,y,name,align='middle')=>'<text x="'+x+'" y="'+y+'" text-anchor="'+align+'">'+name+'</text>';
    let shapes='';
    for(const k of [-100,-50,0,50,100]){
      shapes+='<path d="M'+L+' '+yy(k)+' H'+R+'" stroke="'+(k?'#c8daeb':'#7195b4')+'"/>'+axis(L-6,yy(k)+4,k,'end');
    }
    const maxTicks=Math.min(small?3:6,hist.length);
    for(let j=0;j<maxTicks;j++){
      const i=Math.round(j*(hist.length-1)/Math.max(1,maxTicks-1));
      shapes+=axis(xx(i),B+19,hist[i].date.slice(5),maxTicks===1?'middle':j===0?'start':j===maxTicks-1?'end':'middle');
    }
    for(const [name,col,f] of [...series].reverse()){
      const points=hist.map((x,i)=>xx(i)+','+yy(f(x))).join(' ');
      shapes+='<polyline fill="none" stroke="'+col+'" stroke-width="'+(name==='All'?2.8:1.65)+'" points="'+points+'"/>';
    }
    host.innerHTML='<svg viewBox="0 0 '+w+' '+h+'" tabindex="0" role="slider" aria-label="各共同收盘日净宽度" aria-valuemin="1" aria-valuemax="'+hist.length+'">'+shapes+'<g></g></svg>';
    const svg=host.querySelector('svg');
    let at=hist.length-1;
    function select(i){
      at=Math.min(hist.length-1,Math.max(0,i));
      const x=hist[at];
      svg.setAttribute('aria-valuenow',at+1);
      svg.setAttribute('aria-valuetext',x.date+' · '+signed(x.b)+' pp');
      svg.querySelector('g').innerHTML='<path d="M'+xx(at)+' '+T+'V'+B+'" stroke="#35627c" stroke-dasharray="3 4"/>'+series.map(([,c,f])=>'<circle cx="'+xx(at)+'" cy="'+yy(f(x))+'" r="4" fill="'+c+'" stroke="#fff"/>').join('');
      $('pRead').innerHTML='<b>'+x.date+'</b>'+series.map(([name,c,f])=>'<span style="color:'+c+'">● '+both(name)+' '+signed(f(x))+' pp</span>').join('')+'<span>'+x.bull+' 偏多 · '+x.flat+' 中性 · '+x.bear+' 偏空</span>';
    }
    function inspect(e){const r=svg.getBoundingClientRect();select(Math.round(((e.clientX-r.left)*w/r.width-L)/(R-L)*(hist.length-1)));}
    svg.onpointermove=inspect;svg.onclick=inspect;
    svg.onkeydown=e=>{
      const i=({ArrowLeft:at-1,ArrowRight:at+1,Home:0,End:hist.length-1})[e.key];
      if(i!=null){e.preventDefault();select(i);}
    };
    select(at);
  }
  function breadthView(ctx){
    const {breadth:hist,eligible,omit}=ctx,now=hist.at(-1),prev=hist.at(-6);
    $('pTitle').textContent=both('Market breadth');
    $('pMeta').textContent=now?now.date+' · '+now.n+' 个品种 · '+eligible.length+' 个市场 · 只取共同收盘日':'无共同收盘日';
    if(!now){
      $('pLead').replaceChildren();$('pExplanation').replaceChildren();
      $('pContent').innerHTML=empty('所选日期和筛选条件下还没有共同收盘。');return;
    }
    const delta=prev?now.b-prev.b:null;
    $('pLead').innerHTML=headline('共同收盘日 '+now.date+'，'+now.bull+' 个品种偏多，'+now.flat+' 个中性，'+now.bear+' 个偏空。','净宽度 '+signed(now.b)+' 个百分点。'+(prev?'与 '+prev.date+' 相比'+(Math.abs(delta)<.001?'持平。':(delta>0?'上升 ':'下降 ')+fmt(Math.abs(delta))+' 个百分点。'):'共同样本不足六期。')+'同一品种先平均各市场趋势分数，再计一票。');
    const trail=hist.slice(-Number($('pWindow').value));
    const groups=[['All',now],['China',now.dom],['Offshore',now.off],...now.segments.map((s,i)=>[['Base metals','Precious metals','Ferrous','Battery metals'][i],s])].filter(([,s])=>s.n>0);
    const votes=[...now.votes].sort((a,b)=>b.raw-a.raw);
    $('pContent').innerHTML='<div class="p-two"><section class="lab-box"><div class="lab-row"><h3>净宽度 · Net breadth (pp)</h3><small>'+trail.length+' 个共同收盘</small></div><div id="pPlot"></div><div id="pRead"></div></section>'+
      '<section class="lab-box"><h3>多空分布 · Participation · '+now.date+'</h3>'+
      grid(['Scope','L / N / S','Mix','Net · pp'],groups.map(([k,g])=>[stack(k),g.bull+' / '+g.flat+' / '+g.bear,shareBar(g),val(g.b)]),'p-mix')+
      caption('红色为偏多，灰色为中性，绿色为偏空。各组使用自己的有效品种数作分母。')+'</section></div>'+
      caption('净宽度 =（偏多品种数 − 偏空品种数）÷ 全部有效品种数 × 100。移动鼠标或按左右方向键可以查看图上任一收盘日。下表固定为 '+now.date+'。')+
      heading('One vote per underlying')+
      grid(['Underlying','Venues · trend scores','Mean trend','Vote'],votes.map(v=>[both(v.name),v.g.map(x=>x.a.symbol+' '+signed(x.raw)).join('　·　'),micro(v.raw),tag(label(v.d),v.d>0?'pos':v.d<0?'neg':'')]),'p-votes');
    $('pExplanation').innerHTML=caption('图中只比较当前样本都有收盘的日期，缺一日即跳过，无历史数据的市场不加入该窗口。'+(omit?'本次宽度剔除美国中西部热卷，保留国内热卷，避免把区域对照合并成一个方向。':'')+'跨市场分歧仍可单独查看。');
    breadthChart(trail);
    let w=$('pPlot').clientWidth;
    ro=new ResizeObserver(([e])=>{if(e.contentRect.width>0&&Math.abs(e.contentRect.width-w)>0.5){w=e.contentRect.width;breadthChart(trail);}});
    ro.observe($('pPlot'));
  }

  let redraw,ro,traceResize;
  function draw(u,day,model,level,jump,view){
    ro?.disconnect();
    traceResize?.disconnect();
    const mode=view==='warnings'?'warnings':location.hash.slice(1);
    const focus=['warnings','cross','breadth'].includes(mode)?mode:'pulse';
    const band=Number($('pBand').value);
    const markets=u.map(a=>series(a,day,model,band));
    const latest=markets.map(m=>m.latest||{a:m.a,missing:true}),valid=latest.filter(x=>!x.missing);
    const ps=pairs(markets),strict=ps.filter(x=>!x.proxy&&!x.missing);
    const omit=markets.some(m=>m.a.symbol==='HC0'&&m.byDate.size)&&markets.some(m=>m.a.symbol==='HRC');
    const eligible=markets.filter(m=>m.byDate.size&&(!omit||m.a.symbol!=='HRC'));
    const bs=breadth(eligible,band),b=bs.at(-1);
    const count=fn=>valid.filter(fn).length;
    for(const m of markets)m.reversals=CtaReversals.compute(m.rows);
    const signals=markets.map(m=>m.reversals.at(-1)).filter(Boolean);
    const active=key=>signals.filter(v=>v[key]).length;
    metric('pStages','Trend stages & age',valid.length?'短中长期同向 '+count(x=>x.aligned)+' 个':'—',count(x=>x.d>0)+' 偏多 · '+count(x=>!x.d)+' 中性 · '+count(x=>x.d<0)+' 偏空','pulse'===focus);
    metric('pWarnings','Reversal watch',valid.length?'二级确认 '+active('confirm')+' 个':'—','一级 '+active('early')+' · 三级 '+active('near')+' · 已变号 '+active('actual'),'warnings'===focus);
    metric('pCross','Cross-market',strict.length?strict.filter(x=>x.kind==='Opposite').length+' / '+strict.length:'—','反向组数 / 常规对照 · 强度分歧 '+strict.filter(x=>x.kind==='Strength gap').length,'cross'===focus);
    metric('pBreadth','Market breadth',b?signed(b.b)+' 个百分点':'—',b?b.date+' · '+b.n+' 个品种':'无共同收盘日','breadth'===focus);
    for(const key of ['pSortBox','pFilterBox'])$(key).hidden=focus!=='pulse';
    $('pWindowBox').hidden=focus!=='breadth';
    const ctx={day,markets,latest,valid,level,pairs:ps,breadth:bs,eligible,omit};
    if(focus==='warnings'){
      CtaReversals.show(ctx,{grid,dateLabel,horizons,val,jump},()=>redraw());
      const detail=$('rvTimeline');
      let width=detail.clientWidth;
      traceResize=new ResizeObserver(()=>{
        if(detail.isConnected&&detail.clientWidth&&Math.abs(detail.clientWidth-width)>1){
          width=detail.clientWidth;
          $('rvMarket').dispatchEvent(new Event('change'));
        }
      });
      traceResize.observe(detail);
    }
    else ({pulse:stages,cross,breadth:breadthView})[focus](ctx);
    $('pRules').innerHTML=[
      ['方向与阶段','沿用趋势信号（Trend Signals） 的短、中、长期连续分数。三者等权得到价格趋势分数，按未舍入的原始计算结果分类。分数 ≥ +'+band+' 为偏多，≤ −'+band+' 为偏空，其余为中性。中性时各期限若有相反方向，标为过渡（Transition）。'],
      ['阶段判定顺序','方向明确时，短期逆向为 Countertrend。其次，原方向五个收盘间隔回撤至少 15 分，或短期中性且中期同向，标为减速（Cooling）。其余方向刚形成的前 3 期为新趋势（New trend），起点缺历史则标为趋势已开始（In progress）。之后三项同向为 Aligned，其余为形成中（Building）。顶部卡片统计短、中、长期均同向的市场，不受阶段判定顺序影响。'],
      ['持续时间','统计截至所选日期的连续有效收盘。上一交易日缺失时重计。Trend age 包括连续中性期，Stage age 在方向或阶段变化时重计。Net 的极端期要求同一侧连续达到 90%。切换周报口径只影响仓位与相关门槛。'],
      ['预警与复核','基准取此前 5 个连续收盘内最近一次已持续至少 3 期的非中性方向。价格趋势与原方向相反且连续满两期时记录一次趋势翻向（Trend flip）。短、中期同时连续两期逆向为 S + M risk，仅短期连续两期逆向为 Short risk。二级确认直接沿用以上三种 P2 事件。一级还包括首次逆向、短期连续两期中性、原趋势五期减弱至少 10 分。趋势阶段的减速门槛仍为 15 分。当日绝对涨跌幅达 8% 或预警前一日出现该波动，先核价。净仓位变号（Net flip）单独检查连续两个估算净仓位是否异号。'],
      ['三级翻向预报','近五个有效收盘内存在同向一级信号，当前净仓还在目标反面。取纯价格仓位近三期变化除以 3 为速度，当速度指向零轴，净仓除以速度的绝对值不大于 5 期时提示。四个收盘内不得换报告、断档或出现核价跳点。反向提示、断档和变号会重置观察。三级允许先于二级触发。'],
      ['回看与口径','一级和二级读取价格趋势。三级及已变号跟随当前净仓口径，默认使用可用的报告锚定。切换中性带会同步更新趋势和预警，历史回测固定为 ±10。已变号须两个连续收盘的净仓严格异号，单独记录，不计入提前命中。'],
      ['分歧与宽度','分歧在最近共同日期比较纯价格分数。同向且差距至少 20 分为 Strength gap，强弱方向和类别不变时累计共同期数。宽度按所选市场中同一品种的各交易所分数等权平均，再按中性带计票。统计期内只取样本完整的共同日期。'],
      ['数据与边界','使用本页 CTA 收盘数据和仓位追踪估算。回看按交易日截取，历史价格可能含换月跳点，不保证还原当时全部数据版本。各阈值用于划分观察状态，未做样本外胜率验证。这里不读取个人持仓，也不向模拟盘传递信号。']
    ].map(([h,t])=>'<div><b>'+h+'</b><p>'+t+'</p></div>').join('');
    $('pContent').querySelectorAll('[data-jump]').forEach(b=>b.onclick=()=>jump(b.dataset.jump));
    $('pContent').querySelectorAll('[data-replay]').forEach(b=>b.onclick=()=>{
      $('day').value=b.dataset.replay;
      $('day').dispatchEvent(new Event('change'));window.scrollTo(0,0);
    });
    redraw=()=>draw(u,day,model,level,jump,view);
  }
  for(const control of ['pFilter','pSort','pBand','pWindow'])$(control).onchange=()=>redraw();
  return {draw};
})();
