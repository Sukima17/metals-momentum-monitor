/* Presentation only: neither research verdict nor observation writes to the official book. */
const OldEvidence=(()=>{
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
  return {project,detail};
})();
const OperationReview=(()=>{
  const $=s=>document.querySelector(s), esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  // Old bookmarked A/C views now share the same overview. Keep unrelated parameters and anchors.
  const url=new URL(location.href);
  const retired=['view','variant'].filter(k=>/^[ac]$/i.test(url.searchParams.get(k)||''));
  if(retired.length){
    retired.forEach(k=>url.searchParams.delete(k));
    if(!url.hash)url.hash='operation';
    history.replaceState(history.state,'',url);
  }
  let market,stamp=null,reading=null,serial=0;
  const lots=n=>Number.isInteger(n)?n===0?'0 手（空仓）':(n>0?'多 ':'空 ')+Math.abs(n)+' 手':'待核';
  const dir=s=>s===1?'做多':s===-1?'做空':s===0?'观望':'待核';
  const cell=(k,v,t)=>'<div class="rd-cell"><span>'+esc(k)+'</span><b>'+esc(v)+'</b>'+(t?'<small>'+esc(t)+'</small>':'')+'</div>';
  const methodLabels=['通道共振（FDT 启发）','布林突破＋CCI','多速度均线（EWMAC）','多周期收益动量（TSMOM）'];
  const validVote=n=>[-1,0,1].includes(n);
  const voteName=n=>n===1?'多':n===-1?'空':n===0?'中':'待核';
  function directionCell(a,r,inside){
    const ticket=r.date===a.daily_date?(r.official||r.rule_replay):null;
    if(inside===false)return cell('择优组合规则方向','池外','不参与择优配置');
    const q=ticket?.votes,v=[q?.technical,q?.method,q?.trend];
    if(!inside||ticket?.date!==r.date||!v.every(validVote))return cell('择优组合规则方向','待核','缺同日收盘三票数据');
    const count=n=>v.filter(x=>x===n).length,ld=count(1),sd=count(-1);
    const txt=[ld&&ld+' 多',sd&&sd+' 空',count(0)&&count(0)+' 中'].filter(Boolean).join(' · ');
    return cell('择优组合规则方向',ld>=2?'偏多':sd>=2?'偏空':'未形成方向',txt+(ticket.source==='close_replay'?'｜收盘复算 · 未见同日冻结单':'｜同日正式记录'));
  }
  function officialDetail(a,r,inside){
    const ticket=r.official||r.rule_replay,v=ticket?.votes;
    if(inside===true&&ticket?.source==='close_replay'&&ticket.date===a.daily_date&&ticket.date===r.date&&v)return '<p><b>收盘复算：</b>技术 '+voteName(v.technical)+' · 适配 '+voteName(v.method)+' · 风险趋势 '+voteName(v.trend)+'。仅展示该日规则方向，不是当时冻结的调仓计划，不代表成交。</p>';
    return inside===true&&ticket?.date===a.daily_date&&ticket.date===r.date&&v?'<p><b>择优组合原三票：</b>技术 '+voteName(v.technical)+' · 适配 '+voteName(v.method)+' · 风险趋势 '+voteName(v.trend)+(ticket.source==='continuous_main'?'。来自同日主连收盘冻结单。':'。用同日分月行情复核，并核对正式封存记录。')+'这里是仓位筛选前的方向，不代表已成交。</p>':'';
  }
  function riskCell(r){
    return '<div class="rd-cell rd-risk"><span>风险趋势调整＋波动仓位</span><div>趋势 <strong>'+esc(r.quality||'待核')+'</strong></div><div>仓位 <strong>'+esc(r.vol||'待核')+'</strong></div></div>';
  }
  function consensusView(a,r,lane,opened){
    const entry=r[lane],valid=entry&&entry.date===r.date&&entry.date===a.daily_date&&Array.isArray(entry.votes)&&entry.votes.length===4&&entry.votes.every(validVote);
    const votes=valid?entry.votes:[null,null,null,null], count=n=>votes.filter(v=>v===n).length, l=count(1),s=count(-1);
    const total=valid?l+' 多 · '+s+' 空 · '+count(0)+' 中':'待核';
    const badge=valid?(l>=3?'多数偏多':s>=3?'多数偏空':'未形成多数'):'无同日四票';
    const tone=valid&&l>=3?' long':valid&&s>=3?' short':'';
    const id='four-votes-'+a.id, f=valid?entry.fit:null,src=lane==='main'?'主连':'分月衔接';
    const detail=methodLabels.map((label,i)=>'<div><span>'+esc(label)+'</span><b>'+voteName(votes[i])+'</b></div>').join('');
    const fit=f?'四法多数规则的适配核验：'+(f.passed?'通过':'未通过')+' · '+f.n+' 笔完整往返 · 扣费收益 '+(f.ret>0?'+':'')+f.ret.toFixed(2)+'% · Sharpe '+f.sh.toFixed(2)+'。':'未取得同日可核验的四方法读数，不以中性代填。';
    const box='<button type="button" class="rd-fixed rd-cons-toggle" data-fixed="'+esc(a.id)+'" aria-controls="'+esc(id)+'" aria-expanded="'+opened+'"><span>四法趋势共识 <i>仅观察</i></span><b>'+esc(total)+'</b><small class="rd-major'+tone+'">'+esc(badge)+'</small><small class="rd-chevron">'+(opened?'收起四票 ▴':'展开四票 ▾')+'</small></button>';
    const panel='<section class="rd-ballots" id="'+esc(id)+'" '+(opened?'':'hidden')+' aria-label="'+esc(a.name)+'四法投票"><div class="rd-ballot-head"><b>'+esc(a.name)+' · 四种方法的方向</b><small>'+esc(a.daily_date||'待核')+' · '+src+' · 仅观察</small></div><div class="rd-ballot-list">'+detail+'</div><p>'+esc(fit)+' 只统计方向；至少 3 张同为多或空才标多数。中＝方法当前无方向，不是账户空仓。适配未过仍展示观察票，不参与调仓。</p></section>';
    return {box,panel};
  }
function frozen(p){const f=p?.frozen_plan;if(!p)return '账本待核';return !f?'未冻结':!Number.isInteger(f.target_lots)?'已冻结 · 手数待核':lots(f.target_lots)+(f.stop_exit?' · 收盘止损退出计划':'')}
function soloSummary(row,book){
  const plan=DecisionDates.soloPlan(row,book);
  return [lots(row?.signed_lots),plan.action,plan.target===null?'':plan.label,plan.note].filter(Boolean).join(' ｜ ');
}
function auditPanel(a,r){
  const note=market.paper_trading?.book_day===DecisionDates.expected()?'':'历史账本，仅供复核，不代表当前持仓或待执行指令。';
  const book=market.paper_trading||{},lookup=(rows,id)=>rows?.find(x=>x.asset_id===id),member=id=>book.scope?.some(x=>x.id===id),E=esc,numeric=Number.isFinite,dOf=x=>x?.slice(0,10)||'待核',lot=lots; const p=lookup(book.positions,a.id),f=p?.frozen_plan,v=a.operation_view||{},x=OldEvidence.project(a,book,methodObservation),old=r.legacy_plan;
  const indiv=lookup(book.individual_forced?.accounts,a.id),box=(a,b)=>'<p><b>'+E(a)+'</b> '+E(b)+'</p>';
  const tags={momentum:'5日动量',breakout:'20日突破',trend:'MA20',rsi:'RSI14'},check=v=>v===true?'通过':v===false?'未过':'待核';
  const ff=Object.entries(tags).map(([k,n])=>n+' 多'+check(a.long_factors?.[k])+'/空'+check(a.short_factors?.[k])).join('；');
  const oi=a.position_changes||{},spread=a.calendar_spread||{},curve=spread.status==='ok'&&numeric(spread.spread)?[spread.near_symbol,spread.far_symbol].join(' − ')+' = '+fmt(spread.spread,3)+' '+a.unit+' ｜ '+(spread.as_of||'时间待核'):'未取得可靠月差';
  return '<div class="audit"><p>研究日 '+esc(r.date)+' ｜ 账本日 '+esc(market.paper_trading?.book_day)+' '+note+'</p><h4>① 研究结论与旧四项核验</h4>'+box('本次研究',r.reason||'待核')+Object.values(v.votes||{}).map(z=>box(z.name,(z.label||'待核')+' ｜ '+(z.detail||'无明细'))).join('')+
    box('逐因子核对',ff)+box('资金结构来源', (oi.series_name||oi.method||'口径待核')+' ｜ 5日变化 '+(numeric(oi.week)?fmt(oi.week,2)+'%':'待核')+' ｜ '+(oi.as_of||'日期待核'))+box('近月月差（仅风险观察）',curve+' ｜ '+TradeLevels.spreadCheck(spread)+(numeric(spread.short_near_long_far)&&numeric(spread.long_near_short_far)?' ｜ 卖近买远 '+fmt(spread.short_near_long_far,3)+' 至买近卖远 '+fmt(spread.long_near_short_far,3):''))+box('盘中日 K 开盘',TradeLevels.openingNote(a,market)||'以确认日 K 为准')+
    '<div class="oldbox"><b>原版研究明细 · 不重算正式方向</b>'+OldEvidence.detail(x)+'</div><h4>② 正式账户：实际、冻结和执行分开</h4>'+
    box('1,000 万择优组合',member(a.id)?lot(p?.signed_lots)+' ｜ 下期：'+frozen(p):'候选池外，不适用')+
    (f?box('冻结计划',dOf(f.signal_date)+' 确认 → '+dOf(f.execution_date)+' 待执行；目标月 '+(f.contract||'待核')+'；'+(f.reason||'原因未记录')+'。出票明细只读冻结记录，不用当日研究票补填。'):'')+
    box('逐品种进攻盘',soloSummary(indiv,book))+
    box('旧阶段最近处理计划（封存）',old?dOf(old.signal_date)+' ｜ '+(old.sizing_basis?.method||'方法未留存')+' ｜ '+(old.reason||'原因未记录')+'；不代表新成交或当前冻结目标。':'无对应的可核验记录。')+
    '<p class="snap">影子现任和月末挑战者是留档研究，不是当日换方法。四法趋势共识仅供观察，不参与正式交易。</p></div>';
}
  function row(a,r,lane,opened,ballotsOpen,base){
    const want=DecisionDates.expected();
    const stage=r.stage, state=stage||DecisionDates.researchState(a,r,want),asOf=stage?r.date:a.daily_date;
    if(state==='missing')return '<article class="rd-row" data-asset="'+esc(a.id)+'"><div class="rd-head"><a href="'+esc(ResearchLinks.url(a.id))+'">'+esc(a.name)+'</a><b>等待确认收盘</b></div><p>应核 '+esc(want||'交易日历待维护')+' · 最近确认日 K '+esc(a.daily_date||'待核')+'；尚无同批研究结论。</p></article>';
    const p=market.paper_trading?.positions?.find(x=>x.asset_id===a.id),scope=market.paper_trading?.scope,inside=Array.isArray(scope)?scope.some(x=>x.id===a.id):null;
    const q=p?.signed_lots,hold=inside===false?'池外':!market.paper_trading?.book_day?'账本待核':!Number.isInteger(q)?'待核':q===0?'空仓':q>0?'持多':'持空';
    const action=r.action||'待核',w=a.move_watch||{},v=a.operation_view||{},same=['daily_four_factor','four_factor_fib_atr'].includes(r.key);
    const {box,panel}=consensusView(stage?{...a,daily_date:r.date}:a,r,lane,ballotsOpen);
    const observed=(date,label)=>!date||!label?'待核':label+(date===want?'':' · '+date);
    const context=[['异动观察','蓄势：'+observed(w.setup_date,w.setup?.state)+' / '+(w.move_date||'观察日待核')+'：'+(w.move?.state||'待核')],['PPO 动能',observed(a.trend_diagnostics?.date,v.risk_checks?.momentum?.label)],['资金结构',observed(a.position_changes?.as_of,v.capital_reference)],['近月月差',observed(a.calendar_spread?.as_of?.slice(0,10),v.calendar_reference)+(a.calendar_spread?.status==='ok'?' · '+TradeLevels.spreadCheck(a.calendar_spread):'')]];
    const label=stage==='individual'?'单品种确认':stage==='provisional'?'收盘初判':state==='current'?'最新确认':'非最新 · 历史';
    const freshness='<span class="rd-date '+state+'">'+label+' '+esc(asOf)+'</span>';
    const hd='<div class="rd-head">'+freshness+'<a href="'+esc(ResearchLinks.url(a.id))+'">'+esc(a.name)+'</a><small>'+esc(a.symbol)+'</small><b class="rd-verdict '+(action.includes('多')?'up':action.includes('空')?'down':'')+'">'+esc(action)+'</b><span class="rd-hold">择优组合：'+esc(hold)+(inside&&market.paper_trading?.book_day!==want?' · '+esc(market.paper_trading?.book_day)+' 账':'')+(p?.carry_unmapped?' · 月份待核':'')+'</span></div>';
    const cells=cell('适配方法',r.method?(r.side===0?'无方向':dir(r.side)):r.action?'无合格方法':'待核',r.method||'不以其他框替代')+(stage&&inside!==false?cell('择优组合规则方向','待整批确认','研究不用于调仓'):directionCell(a,r,inside))+cell('四因子触发',r.factor||'待核',same?'同源 · 不重复确认':r.lc!=null?'多 '+r.lc+'/4 · 空 '+r.sc+'/4':'')+riskCell(r);
    const c=a.strategy_selection?.candidates?.find(x=>x.key===r.key),fit=c?'适配记录：'+c.trades+' 笔，Sharpe '+Number(c.sharpe).toFixed(2)+'，扣费收益 '+Number(c.net_return_pct).toFixed(2)+'%。':'';
    const stageInfo=stage?'<p><b>'+label+' · '+esc(r.date)+'</b> '+(stage==='individual'?'日线与结算价已核验':'完整 5 分钟线合成，待日线确认')+' · 收盘 '+esc(r.close)+'。不参与盯市、冻结或成交。'+esc(r.note||'')+'</p>':'';
    const evidence=stage?stageInfo:officialDetail(a,r,inside)+'<p>'+esc(fit)+' 当日原方法排名首选：'+esc(a.strategy_selection?.selected?.name||'无')+'；研究排除20日风险调整趋势后：'+esc(r.method||'—')+'。Q = '+esc(Number.isFinite(r.q)?r.q.toFixed(2):'—')+'。'+esc(a.volatility_control?.note||'')+'</p>';
    const audit=stage?(base.date?'<h4>以下为上次正式快照 · '+esc(base.date)+'，不是本次研究依据</h4>'+auditPanel(a,base):''):auditPanel(a,r);
    return '<article class="rd-row" data-freshness="'+state+'" data-asset="'+esc(a.id)+'"><div class="rd-line">'+hd+'<div class="rd-cells">'+cells+'</div>'+box+'</div><div class="rd-strip">'+context.map(([k,t])=>'<span><b>'+k+'</b>'+esc(t||'待核')+'</span>').join('')+'</div>'+panel+'<details class="rd-more"'+(opened?' open':'')+'><summary>判断依据</summary><p><b>'+esc(action)+'：</b>'+esc(r.reason||r.error||'等待同日研究数据')+'。研究结论不是订单。</p>'+evidence+'<p>观察源：'+(lane==='main'?'主连（可能含换月价差）':'分月衔接')+'；只观察，不参与投票、调仓或交易。 <a href="'+esc(ResearchLinks.url(a.id))+'">品种研究 →</a></p>'+audit+'</details></article>';
  }
  function draw(){
    const all=market.assets||[],opts=$('#rdAsset'),saved=opts.value;
    const optionHTML='<option value="">全部品种</option>'+all.map(a=>'<option value="'+esc(a.id)+'">'+esc(a.name)+'</option>').join('');
    if(opts.innerHTML!==optionHTML){opts.innerHTML=optionHTML;opts.value=saved}
    if(typeof window!=='undefined')window.CloseReview?.render(market,opts.value);
    const open=new Set([...document.querySelectorAll('.rd-row:has(.rd-more[open])')].map(x=>x.dataset.asset));
    const openedVotes=new Set([...document.querySelectorAll('.rd-cons-toggle[aria-expanded=true]')].map(x=>x.dataset.fixed));
    const want=DecisionDates.expected();
    const base=a=>{const r=reading?.rows?.[a.id];return r&&r.date===a.daily_date?r:{error:'缺同批次确认收盘研究数据'}};
    const get=a=>{
      const p=staged.get(a.id);
      return p&&p.date===want&&(!a.daily_date||a.daily_date<want)?p:base(a);
    };
    const visible=all.filter(a=>(!opts.value||opts.value===a.id)&&($('#rdAction').value==='全部'||$('#rdAction').value===(get(a).action||'待核')));
    const states=all.map(a=>get(a).stage||DecisionDates.researchState(a,base(a),want));
    const count=k=>states.filter(x=>x===k).length;
    const n=count('current');
    const available=n+count('individual')+count('provisional');
    const today=new Date(Date.now()+8*3600000).toISOString().slice(0,10);
    const title=want===today?'今日研究':'本期研究';
    const breakdown=[['current','整批已核'],['individual','单品种确认'],['provisional','收盘初判'],['previous','上次结论'],['missing','待核']]
      .map(([k,label])=>count(k)?' · '+label+' '+count(k):'').join('');
    $('#operationDate').textContent=(want||'日历待核')+' · '+(n===all.length?
      '正式研究已发布 '+n+'/'+all.length:title+' '+available+'/'+all.length+breakdown+' · 整批待确认');
    $('#operationCount').textContent=visible.length+' / '+all.length+' 个品种 · 四法仅观察，不参与调仓'+(n<all.length?' · 初判和单品种确认仅供研究，正式盯市与冻结另核':'');
    $('#operationRows').innerHTML=visible.map(a=>row(a,get(a),$('#rdLane').value,open.has(a.id),openedVotes.has(a.id),base(a))).join('')||'没有匹配品种。';
    for(const btn of document.querySelectorAll('.rd-cons-toggle'))btn.onclick=()=>{const panel=document.getElementById(btn.getAttribute('aria-controls'));panel.hidden=!panel.hidden;btn.setAttribute('aria-expanded',String(!panel.hidden));btn.querySelector('.rd-chevron').textContent=panel.hidden?'展开四票 ▾':'收起四票 ▴'};
    for(const el of [opts,$('#rdAction'),$('#rdLane')])el.onchange=draw;
  }
  // The overlay is deliberately private to this view, never merged into latest.json.
  const staged=new Map();
  const stageURL='https://raw.githubusercontent.com/Sukima17/metals-momentum-monitor/codex/intraday-prices/overview-stage.json';
  async function readStage(day,id){
    if(!day||location.hostname!=='sukima17.github.io'||market.assets?.every(a=>a.daily_date===day))return;
    try{
      const res=await fetch(stageURL+'?slot='+Math.floor(Date.now()/60000),{cache:'no-store',signal:AbortSignal.timeout(5000)});
      if(!res.ok)return;
      const data=await res.json(),at=Date.parse(data?.published_at);
      if(id!==serial||data?.schema!==1||data.day!==day||!Number.isFinite(at)||at>Date.now()+90000||
        at<Date.parse(day+'T15:05:00+08:00')||at>=Date.parse(day+'T21:00:00+08:00'))return;
      for(const a of market.assets||[]){
        const r=data.rows?.[a.id],prev=staged.get(a.id);
        if(!r||r.date!==day||r.symbol!==a.symbol||!Number.isFinite(r.close)||r.close<=0||
           !['顺势做多','顺势做空','观察偏多','观察偏空','观望'].includes(r.action)||
           !['provisional','individual'].includes(r.stage)||r.stage==='individual'&&at<Date.parse(day+'T15:15:00+08:00'))continue;
        if(prev?.date===day&&(prev.at>at||prev.stage==='individual'&&r.stage!=='individual'))continue;
        staged.set(a.id,{...r,at});
      }
    }catch{} // Keep the dated official view when the optional feed is unavailable.
  }
  async function render(data){
    market=data;
    const id=++serial,key=data.generated_at,day=DecisionDates.expected();
    if(stamp!==key){stamp=key;reading=null}
    draw();
    const preview=readStage(day,id);
    if(key&&!reading){
      try{
        const res=await fetch('overview-close.json?t='+encodeURIComponent(key),{cache:'no-store'});
        if(!res.ok)throw Error('研究包未就绪');
        const blob=await res.json();
        if(serial===id&&blob.snapshot===key){reading=blob;draw()}
      }catch{}
    }
    await preview;
    if(serial===id&&staged.size)draw();
  }
  return {render};
})();
