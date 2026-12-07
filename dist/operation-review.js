/* Read-only projections of the research snapshot, the dated observation and the selective book. */
const OperationReview=(()=>{
  const esc=v=>String(v??"—").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const day=x=>String(x||"").slice(0,10)||"待核";
  const lots=n=>Number.isInteger(n)?(n===0?"空仓":(n>0?"多 ":"空 ")+Math.abs(n)+" 手"):"待核";
  const side=n=>n===1?"偏多":n===-1?"偏空":n===0?"中性":"待核";
  const method=(a,key)=>key?((a.strategy_selection?.candidates||[]).find(c=>c.key===key)?.name||
    (a.strategy_comparison||[]).find(c=>c.key===key)?.name||key):"无达标方法";
  const planMethod=p=>p?.sizing_basis&&Object.hasOwn(p.sizing_basis,"method")?(p.sizing_basis.method||"无达标方法"):"未记录";
  function family(k){
    if(k==="risk_adjusted_trend")return ["shared","②③ 共用20日趋势","适配方法与风险调整趋势使用同一段价格、波动数据；过滤条件不同，不能视为两份独立证据。"];
    if(["daily_four_factor","four_factor_fib_atr"].includes(k))return ["shared","①② 共用日线四因子","技术方向与适配方法共享四因子入场依据；多周期确认或持仓管理不同，两项仍可能不同向。"];
    if(k==="tsmom_ensemble")return ["partial","②③ 部分重合","TSMOM 的20日收益与风险调整趋势共用；60日、120日两段不同，不是整票重复。"];
    return k?["other","未识别明确同源","未发现上述明确重合，不代表价格信号统计独立。"]:["none","② 暂无方法票","无达标研究方法不代表看空，也不代表正式组合必须空仓。"];
  }
  function project(a,book,obs){
    const selection=a.strategy_selection, winner=selection?.selected, valid=!!selection&&a.status!=="missing";
    const v=a.operation_view||{},scope=Array.isArray(book?.scope)?book.scope.some(x=>x.id===a.id):null;
    const p=book?.positions?.find(x=>x.asset_id===a.id), s=obs?.rows?.[a.id];
    return {a,v,winner,p,s,scope,obs,book,valid,
      first:valid?(winner?.name||method(a,winner?.key)):"研究数据待核",
      lin:valid?family(winner?.key):["unknown","依据待核","当前快照缺少方法证据，不从前端自行挑选冠军。"],
      current:scope===false?"候选池外":lots(p?.signed_lots),
      next:scope===false?"不适用":!p?"账本待核":!p.frozen_plan?"未冻结":lots(p.frozen_plan.target_lots)};
  }
  function shadowName(x,which){
    if(x.scope===false)return "不适用";
    if(!x.s)return "尚无留档";
    if(which==="challenger"&&!x.s.challenger)return "尚未提名";
    return method(x.a,x.s[which]);
  }
  const label=(name,value,sub="")=>'<span class="or-field"><small>'+esc(name)+'</small><b>'+esc(value)+'</b>'+(sub?'<em>'+esc(sub)+'</em>':'')+'</span>';
  const badge=x=>'<span class="or-family '+x.lin[0]+'">'+esc(x.lin[1])+'</span>';
  function boxes(x){
    const votes=x.v.votes||{};
    return '<span class="or-votes">'+[['technical','① 技术方向'],['method','② 适配方法'],['trend','③ 风险调整趋势'],['volatility','④ 波动仓位']].map(([k,n])=>{
      const v=votes[k];return '<span class="or-vote" data-tone="'+(k==='volatility'?'risk':v?.side===1?'long':v?.side===-1?'short':'neutral')+'">'+label(n,v?.label||"待核",k==='method'?x.winner?.name:k==='trend'&&Number.isFinite(x.v.risk_adjusted_trend)?x.v.risk_adjusted_trend.toFixed(2):k==='volatility'?v?.detail:"")+'</span>';
    }).join('')+'</span>';
  }
  function detail(x){
    const {a,v,p,s,obs}=x,f=p?.frozen_plan,prev=p?.executed_plan,r=v.risk_checks||{},w=a.move_watch;
    const blockers=Object.values(v.entry_blocks||{}).map(b=>b.detail||b.label).filter(Boolean);
    const conflicts=[...new Set([...blockers,...(v.conflicts||[])])];
    const frozen=f?.votes;
    const diff=frozen&&day(f.signal_date)===day(a.daily_date)?[['technical','技术'],['method','方法'],['trend','趋势']].filter(([k])=>[-1,0,1].includes(v.votes?.[k]?.side)&&[-1,0,1].includes(frozen[k])&&v.votes[k].side!==frozen[k]).map(([k,n])=>n+'票：研究摘要'+side(v.votes[k].side)+'；正式冻结'+side(frozen[k])):[];
    const guard=s?'固定对照（20/60/120日）：'+side(s.fixed_direction)+(s.suspended?' · 影子方法票暂停':''):'无影子观察可供比较';
    const frozenVotes=frozen?['technical','method','trend'].map((k,i)=>['技术','方法','趋势'][i]+'：'+(k==='method'&&!f.sizing_basis?.method&&frozen[k]===0?'无方法（计0）':side(frozen[k]))).join(' · '):'未留存';
    return '<div class="or-details"><p><b>依据关系：</b>'+esc(x.lin[2])+'</p><p><b>未通过 / 冲突：</b>'+esc(conflicts.join('；')||(v.entry_ready?'研究条件满足，不等于开仓':'无已记录原因'))+'</p>'+
      '<div class="or-ident">'+label('当日研究第一名',x.first,'研究日 '+day(a.daily_date))+label('影子现任',shadowName(x,'incumbent'),s?'留档 '+obs.day:'')+label('月末挑战者',shadowName(x,'challenger'),s?'留档 '+obs.day:'')+label('固定对照',s?side(s.fixed_direction):'不适用','非正式仓位')+'</div>'+
      (x.scope===false?'<p>候选池外：没有对应的择优组合计划或实持。</p>':'<p><b>正式择优组合：</b>当前 '+esc(x.current)+' · 下期 '+esc(x.next)+'。上次处理计划的方法：'+esc(planMethod(prev))+'（信号日 '+esc(day(prev?.signal_date))+'，不等于发生新成交）。</p>'+
      (f?'<p><b>已冻结：</b>'+esc(planMethod(f))+' · '+esc(day(f.signal_date))+' → '+esc(day(f.execution_date))+' · '+esc(frozenVotes)+'。'+(f.reason?' 依据：'+esc(f.reason):'')+'</p>':'<p>没有可核验的冻结计划；未使用盘中试算手数代替。</p>'))+
      (diff.length?'<p class="or-diff"><b>研究与冻结口径不同：</b>'+esc(diff.join('；'))+'。保留原票，不推断成交。</p>':'')+
      (s?'<p>'+esc(guard)+'。影子仅供研究，未启用自动替换。</p>':'')+
      '<div class="or-observe"><p><b>PPO动能 / 量价持仓</b> '+esc(r.momentum?.detail||r.momentum?.label)+' / '+esc(r.positioning?.detail||r.positioning?.label)+'</p></div>'+
      (v.risk_warnings?.length?'<p><b>风险提示（不计方向票）：</b>'+esc(v.risk_warnings.join('；'))+'</p>':'')+
      (w?.setup&&w?.move?'<details><summary>查看异动依据和时段</summary>'+moveEvidence(w)+'</details>':'')+
      '<a class="asset-page-link" href="asset.html?id='+encodeURIComponent(a.id)+'#factors">品种四因子与技术全景 →</a></div>';
  }
  function riskStrip(x){
    const {a,v}=x,w=a.move_watch||{},spread=v.calendar_spread||a.calendar_spread||{};
    const item=(title,description,warn)=>'<span class="risk-item'+(warn?' risk-flag':'')+'"><strong>'+esc(title)+'</strong><span>'+esc(description)+'</span></span>';
    const alignment=v.capital_alignment==='确认'?'同向参考':v.capital_alignment;
    const tag=(terms)=>terms.filter(Boolean).join(' · ')||'待核';
    const curve=v.calendar_reference?.split(' · ').at(-1);
    const delta=spread.status==='ok'&&Number.isFinite(spread.spread)?(spread.spread>0?'+':'')+spread.spread.toLocaleString('zh-CN',{maximumFractionDigits:4})+(a.unit?' '+a.unit:''):null;
    const momentum=v.risk_checks?.momentum;
    const pace=['clear','alert'].includes(momentum?.status)&&momentum.label?momentum.label:null;
    return '<span class="or-risk-strip" aria-label="风险观察，不参与方向投票">'+
      item('异动观察','蓄势：'+(w.setup?.state||'待核')+' / 当日：'+(w.move?.state||'待核'),w.setup?.active||w.move?.active)+
      item('PPO 柱动能',pace||'待核',!!pace&&momentum.status==='alert')+
      item('资金结构',tag([v.capital_reference,alignment]),alignment==='背离'||v.capital_reference?.includes('警惕'))+
      item('近月月差',tag([curve,delta,v.calendar_alignment]),v.calendar_alignment==='风险提示')+'</span>';
  }
  function row(x,c){
    const name='<span class="or-instrument"><b><a class="research-link" aria-label="'+esc(x.a.name+'独立研究页')+'" href="'+ResearchLinks.url(x.a.id)+'">'+esc(x.a.name)+'</a></b><small>'+esc(x.a.symbol)+'</small></span>';
    const cells=c?label("研究第一名",x.first)+label("影子现任",shadowName(x,"incumbent"))+label("月末挑战者",shadowName(x,"challenger"))+label("实际持仓",x.current)+label("下期冻结目标",x.next):
      '<b class="or-action">'+esc(x.v.action||"研究判断待核")+'</b>'+boxes(x)+badge(x);
    return '<details class="or-row" data-asset="'+esc(x.a.id)+'"><summary>'+name+cells+'<span class="or-more">详情</span>'+riskStrip(x)+'</summary>'+(c?boxes(x)+badge(x):'')+detail(x)+'</details>';
  }
  let mode=null;
  function render(data){
    const parent=document.querySelector('#operation'),rows=document.querySelector('#operationRows');
    const params=new URLSearchParams(location.search);
    if(mode===null)mode=(params.get('view')||params.get('variant'))?.toUpperCase()==='C'?'C':'A';
    const open=new Set([...rows.querySelectorAll('.or-row[open]')].map(el=>el.dataset.asset));
    const filter=document.querySelector('#operationFilter'),watch=document.querySelector('#moveWatchFilter');
    const obs=typeof methodObservation!=='undefined'?methodObservation:null;
    const all=data.assets.map(a=>project(a,data.paper_trading,obs));
    const visible=all.filter(x=>{
      const w=x.a.move_watch||{}, checks=Object.values(x.v.risk_checks||{});
      if(watch.value==='unknown'&&![w.setup,w.move].some(t=>!t||t.state==='待核'))return false;
      if(['setup','move'].includes(watch.value)&&!w[watch.value]?.active)return false;
      return filter.value==='all'||filter.value===x.lin[0]||(filter.value==='ready'&&x.v.entry_ready)||(filter.value==='scope'&&x.scope)||(filter.value==='alert'&&checks.some(t=>t.status==='alert'))||(filter.value==='unavailable'&&(checks.length!==2||checks.some(t=>t.status==='unavailable')));
    });
    const c=mode==='C';parent.dataset.view=mode;
    document.querySelector('#operationDate').textContent='研究日 '+[...new Set(all.map(x=>day(x.a.daily_date)))].sort().join(' / ');
    document.querySelector('#operationCount').textContent=visible.length+' / '+all.length+' 个品种';
    document.querySelector('#orContext').textContent=c?'正式账本：'+(data.paper_trading?.updated_at||'待核')+' · 影子最近留档：'+(obs?.day||'无')+'（非实时、非实持）。未冻结不等于目标为零；下列观察不计票。':'四项核验保留原票。品种名直达研究页；异动、PPO 柱动能、资金结构、近月月差仅供观察，不增减票数。点「详情」查看未通过原因。';
    rows.innerHTML=visible.map(x=>row(x,c)).join('')||'<p class="panel-note">当前筛选无匹配品种。</p>';
    const lines=[...rows.querySelectorAll('.or-row')],toggle=document.querySelector('#operationToggle');
    const update=()=>{toggle.disabled=!lines.length;toggle.textContent=lines.length&&lines.every(d=>d.open)?'收起全部核验':'展开全部核验'};
    lines.forEach(d=>{d.open=open.has(d.dataset.asset);d.ontoggle=update});
    toggle.onclick=()=>{const expand=lines.some(d=>!d.open);lines.forEach(d=>d.open=expand);update()};update();
    filter.onchange=watch.onchange=()=>render(data);
    parent.querySelectorAll('[data-operation-view]').forEach(b=>{
      b.setAttribute('aria-pressed',String(b.dataset.operationView===mode));
      b.onclick=()=>{mode=b.dataset.operationView;const u=new URL(location.href);u.searchParams.delete('variant');if(mode==='C')u.searchParams.set('view','C');else u.searchParams.delete('view');u.hash='operation';history.replaceState(null,'',u);render(data)};
    });
  }
  return {render,project,family,riskStrip};
})();
if(typeof module!=='undefined')module.exports=OperationReview;
