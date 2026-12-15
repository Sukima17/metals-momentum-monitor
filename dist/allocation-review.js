const allocationReview=(function createAllocationReview(){
  let archive=null,error="",selected="";
  const el=id=>document.getElementById(id);
  const number=n=>typeof n==="number"&&Number.isFinite(n);
  const n=(v,d=2)=>number(v)?fmt(v,d):"未记录";
  const pc=v=>number(v)?`${n(v)}%`:"未记录";
  const lots=v=>!number(v)?"未记录":v===0?"空仓":`${v>0?"多":"空"}${Math.abs(v)}手`;
  const text=escape=>escapeHtml(escape??"未记录");
  const fillDate=r=>r.execution_date||String(r.time||"").slice(0,10);
  const from=r=>r.from_lots, to=r=>r.to_lots;
  function tradeKind(r){
    if(r.initial_balance)return r.fill_basis==='retrospective_open'?'夜盘起始仓 · 事后补录':'日盘起始仓 · 事后补录';
    if(r.action==="移仓开新"||r.action==="移仓平旧")return r.action;
    const a=from(r),b=to(r);
    if(!number(a)||!number(b))return "变更";
    if(a===0)return "开仓";
    if(b===0)return r.stop_exit_trigger||r.reason==="hard_stop_exit"||/止损.*退出/.test(r.allocation_reason||"")?"止损退出":"平仓";
    if(a*b<0)return "反手";
    return Math.abs(b)>Math.abs(a)?"加仓":Math.abs(b)<Math.abs(a)?"减仓":"持平";
  }
  const voteText=v=>!v||Array.isArray(v)?"未留存三项分票":Object.entries({method:"适配",technical:"技术",trend:"趋势"}).map(([k,name])=>`${name}${v[k]===1?"偏多":v[k]===-1?"偏空":v[k]===0?"中性":"待核"}`).join(" / ");
  function budgetText(b){
    if(b?.sizing_policy==="post_cap_v1"){
      const net=b.budget_pct+1e-7<b.pre_vol_budget_pct*b.vol_multiplier?"，再按净敞口限制缩减":"";
      return `限额后预算 ${pc(b.pre_vol_budget_pct)} × 波动系数 ${n(b.vol_multiplier)}${net} → 最终预算 ${pc(b.budget_pct)}。按权益 ${money(b.equity)} × 最终预算 ÷ 每手保证金 ${money(b.margin_per_lot)} 向下取整。定仓参考价 ${n(b.reference_price)}；入选评分 ${n(b.score)}。`;
    }
    return b?`预算占权益 ${pc(b.budget_pct)} × 权益 ${money(b.equity)} ÷ 每手保证金 ${money(b.margin_per_lot)}，手数向下取整。定仓参考价 ${n(b.reference_price)}；波动缩放 ×${n(b.vol_multiplier)}，配置评分 ${n(b.score)}。`:"该次定仓的权益、预算及每手保证金未留存，无法再拆解手数变化。";
  }
  // Compare the executed and frozen decisions, never current mark-to-market signals.
  function verifiedCloseContext(asset,prev,date,sign,change){
    if(!asset||asset.daily_date!==date||asset.trend_quality?.status!=="ok"||!number(prev.risk_adjusted_trend))return null;
    const rows=(asset.sparkline||[]).filter(r=>r.time<=date);
    if(rows.some((r,i)=>!/^\d{4}-\d{2}-\d{2}$/.test(r.time)||!number(r.value)||r.value<=0||(i&&r.time<=rows[i-1].time)))return null;
    function read(t){
      const i=rows.findIndex(r=>r.time===t);if(i<20)return null;
      const v=rows.slice(i-20,i+1).map(r=>r.value), daily=v.slice(1).map((x,j)=>x/v[j]-1);
      const mean=daily.reduce((a,b)=>a+b,0)/20;
      const vol=Math.sqrt(daily.reduce((s,r)=>s+(r-mean)**2,0)/19*20);
      return vol>0?{trend:(v[20]/v[0]-1)/vol,vol:vol*100}:null;
    }
    const a=read(prev.signal_date),b=read(date),q=asset.trend_quality;
    // Reject stale, rounded, revised or mismatched inputs; never substitute a forming bar.
    const same=(x,y)=>number(x)&&number(y)&&Math.abs(x-y)<1e-6;
    if(!a||!b||!same(a.trend,prev.risk_adjusted_trend)||!same(b.trend,q.risk_adjusted_trend)||!same(b.vol,q.volatility_20d_pct))return null;
    const tags=[],rounded=x=>Number(x.toFixed(2));
    const strength=x=>rounded(Math.min(2,Math.max(.25,Math.abs(x))));
    if(a.trend*sign>0&&b.trend*sign>0&&(strength(b.trend)-strength(a.trend))*change>0)tags.push(change<0?"趋势转弱":"趋势增强");
    if((rounded(Math.max(3,b.vol))-rounded(Math.max(3,a.vol)))*(-change)>0)tags.push(change<0?"20日波动率升高":"20日波动率下降");
    return {tags,detail:`${prev.signal_date}→${date} 确认日K：风险调整趋势 ${n(a.trend)}→${n(b.trend)}，20日波动 ${pc(a.vol)}→${pc(b.vol)}。`};
  }
  function planChange(p,r,asset){
    const a=r.signed_lots,b=r.next_target_lots;
    const out=(label,headline,detail="",tone="normal")=>({label,headline,detail,tone});
    if(!number(a)||!number(b)||!r.next_signal_date||("frozen_plan" in r&&!r.frozen_plan)||(!r.next_action_reason&&!r.frozen_plan))
      return out("待核","没有完整的下期冻结目标");
    const side=x=>x>0?"多":"空", difference=Math.abs(b)-Math.abs(a);
    const action=a===b?(b?"持仓不变":"维持空仓"):!a?`开${side(b)} ${Math.abs(b)}手`:!b?`平${side(a)} ${Math.abs(a)}手`:a*b<0?`${side(a)}转${side(b)}`:`${difference>0?"加":"减"}${side(b)} ${Math.abs(difference)}手`;
    const clean=(r.next_action_reason||r.frozen_plan?.reason||"").split("；").filter(t=>!t.includes("近月月差")).join("；").replaceAll("置信度","配置系数");
    if(r.stop_exit_scheduled&&a&&!b){
      const s=(p.stop_events||[]).find(t=>t.symbol===r.symbol&&t.date===r.stop_triggered_date&&t.mode==="close_confirmed_pending_exit"&&t.side===Math.sign(a));
      const evidence=s&&number(s.confirmed_close)&&number(s.stop_price)?`${s.date} 收盘 ${n(s.confirmed_close)} ${a>0?"≤":"≥"} 止损线 ${n(s.stop_price)}`:"收盘已确认越线";
      return out(action,"收盘止损",evidence+"，计划下期开盘退出。","stop");
    }
    if(!b){
      const cause=clean.includes("未进入前")?"未进入组合入选名额":clean.includes("未取得两票")?"方向未获两票同向":clean.includes("不足主连参考价1手")?"预算不足一手":a?"常规退出":"本期未配置";
      return out(action,cause,clean||"无进一步冻结依据。");
    }
    if(a===b)return out(action,"冻结目标手数未变");
    if(!a||a*b<0)return out(action,clean||"模型生成新方向目标",r.frozen_plan?.votes?voteText(r.frozen_plan.votes):"");
    const k=difference>0?1:-1, next=r.frozen_plan;
    let prev=r.executed_plan;
    // Legacy fallback only when a dated fill on THIS plan day establishes the
    // actual starting lots. Values saved before margin budgeting are not comparable.
    const start=p.rule_changes?.find(c=>c.version==="margin_budget_v3")?.time?.slice(0,10);
    if(!prev&&start){const t=p.recent_changes?.find(t=>t.symbol===r.symbol&&t.execution_date===r.next_signal_date&&t.to_lots===a&&t.signal_date>start&&t.signal_date<r.next_signal_date);
      if(t)prev={target_lots:t.to_lots,signal_date:t.signal_date,target_weight:number(t.target_weight_pct)?t.target_weight_pct/100:null,risk_adjusted_trend:t.risk_adjusted_trend,noise_ratio:t.noise_ratio,sizing_basis:t.sizing_basis};
    }
    if(!prev||prev.target_lots!==a||!prev.signal_date||prev.signal_date>=r.next_signal_date||(next&&(next.target_lots!==b||next.signal_date!==r.next_signal_date)))
      return out(action,"按冻结目标再平衡","两期定仓依据不齐，无法区分趋势、波动或预算影响。");
    const prevSize=prev.sizing_basis||{},nextSize=next?.sizing_basis||r.next_sizing_basis||{};
    const move=(u,v,dir)=>number(u)&&number(v)&&(v-u)*dir>1e-8;
    const weight=number(prev.target_weight)?Math.abs(prev.target_weight)*100:null;
    const budgetMoves=move(prevSize.budget_pct,nextSize.budget_pct,k);
    const roundedMoves=move(weight,r.next_budget_pct,k);
    const mechanical=[],factors=[],evidence=[];
    const compare=(name,u,v,d=2,suffix="")=>`${name} ${n(u,d)}${suffix}→${n(v,d)}${suffix}`;
    if(budgetMoves){mechanical.push(k<0?"预算权重下调":"预算权重上调");evidence.push(compare("取整前预算",prevSize.budget_pct,nextSize.budget_pct,2,"%"))}
    else if(roundedMoves)evidence.push(compare("两期冻结权重",weight,r.next_budget_pct,2,"%"));
    if(move(prevSize.margin_per_lot,nextSize.margin_per_lot,-k)){mechanical.push(k<0?"每手保证金上升":"每手保证金下降");evidence.push(compare("每手保证金",prevSize.margin_per_lot,nextSize.margin_per_lot,0,"元"))}
    if(move(prevSize.equity,nextSize.equity,k)){mechanical.push(k<0?"定仓权益下降":"定仓权益上升");evidence.push(compare("权益",prevSize.equity/10000,nextSize.equity/10000,1,"万"))}
    const strength=v=>Math.max(.25,Math.min(2,Math.abs(v)));
    if(budgetMoves&&move(prevSize.score,nextSize.score,k)&&next){
      const t=prev.risk_adjusted_trend,u=next.risk_adjusted_trend;
      if(number(t)&&number(u)&&Math.sign(t)===Math.sign(b)&&Math.sign(u)===Math.sign(b)&&move(strength(t),strength(u),k)){
        factors.push(k<0?"趋势转弱":"趋势增强");evidence.push(compare("风险调整趋势",t,u))}
      if(move(prevSize.vol_multiplier,nextSize.vol_multiplier,k)){
        factors.push(k<0?"波动控仓收紧":"波动控仓放宽");evidence.push(compare("波动仓位系数",prevSize.vol_multiplier,nextSize.vol_multiplier))}
      const vol1=prevSize.volatility_20d_pct,vol2=nextSize.volatility_20d_pct;
      if(number(vol1)&&number(vol2)&&move(Math.max(3,vol1),Math.max(3,vol2),-k)){
        factors.push(k<0?"20日波动率升高":"20日波动率下降");evidence.push(compare("20日波动",vol1,vol2,2,"%"))}
      if(move(prev.noise_ratio,next.noise_ratio,-k)){factors.push(k<0?"短期噪音加大":"短期噪音下降");evidence.push(compare("噪音比",prev.noise_ratio,next.noise_ratio))}
      if(move(prevSize.conviction,nextSize.conviction,k)){factors.push(k<0?"方向一致性下降":"方向一致性增强");evidence.push(compare("配置系数",prevSize.conviction,nextSize.conviction))}
    }
    let headline=[...mechanical,...(factors.length?["同向评分分项："+factors.join("、")]:[])].join("；")||(roundedMoves?(k<0?"冻结目标权重下降":"冻结目标权重上升"):"按冻结目标再平衡");
    if(!number(prevSize.budget_pct)||!number(nextSize.budget_pct)){
      const ctx=verifiedCloseContext(asset,prev,r.next_signal_date,Math.sign(b),k);
      if(ctx){if(ctx.tags.length)headline+="；同期："+ctx.tags.join("、");evidence.push(ctx.detail+"旧定仓参数未存齐，不能认定单一主因")}
      else evidence.push("定仓参数不全，趋势与波动影响无法拆分");
    }
    else if(!evidence.length)evidence.push("仅能确认目标变化，未识别出单一原因");
    return out(action,headline,evidence.join("；")+"。");
  }
  function visibleBasis(p,r){
    const f=r.frozen_plan,prev=r.executed_plan;
    if(p.viewState==='registered'){
      const entry=r.initial_entry;
      return {action:entry?(entry.fill_basis==='retrospective_open'?'夜盘':'日盘')+'起始仓 · 事后补录':'无起始仓',
        reason:entry?'开空 '+r.lots+' 手，开盘 '+n(entry.price)+'，含滑点成本 '+money(entry.costs_cny):'未冻结下期目标。',
        budget:entry?entry.votes.label+' · '+budgetText(entry.sizing_basis):'起始预算 0，下期未冻结。'};
    }
    const historic=prev&&number(r.signed_lots)&&prev.target_lots===r.signed_lots&&prev.signal_date<prev.execution_date&&prev.execution_date<=p.book_day;
    if(!f){
      const current=historic?'现仓上次定仓（'+prev.signal_date+' 信号 → '+prev.execution_date+' 执行）：'+(prev.reason||'原因未留存').replaceAll('置信度','配置系数')+'。'+budgetText(prev.sizing_basis):
        p.viewState==='opening'?'尚无首次定仓。':'现仓历史定仓依据未留全，不按今天行情倒推。';
      if(r.planUnverified)return {action:'冻结单待核',reason:'记录未通过同日、执行日或冻结时间核验，不采信试算手数。',budget:'下期预算待核。'+current};
      return {action:p.viewState==='review'?'待核':p.viewState==='opening'?'尚未起算':'无调仓指令',
        reason:p.viewState==='opening'?'开户空仓；尚无首次冻结单。':p.planNote,budget:'下期预算未冻结。'+current};
    }
    const why=planChange(p,r,state.data.assets.find(a=>a.symbol===r.symbol));
    const explanation=BookInspector.frozenWhy(p.key,r);
    const extra=p.key==='allocation'&&why.detail&&!r.stop_exit_scheduled?why.detail:(f.reason||'');
    return {action:why.label,reason:explanation+(extra&&extra!==explanation?'；'+extra:''),
      budget:f.sizing_basis?budgetText(f.sizing_basis):f.target_lots===0?'冻结目标 0 手，不占目标保证金。':'该次预算明细未留存，不推算。'};
  }
  function renderWeights(p){
    const map=new Map(p.positions.map(r=>[r.symbol,r]));
    const totals=p.positions.map(r=>r.margin_usage_pct),gross=p.positions.length===p.scope.length&&totals.every(number)?pc(totals.reduce((a,b)=>a+b,0)):'待核';
    el("arWeightTime").textContent=(p.positions.some(r=>r.frozen_plan)?BookInspector.freezeStamp(p):p.planNote)+' 目标交易日：'+(p.next_session||'待核')+'。当前保证金占权益 '+gross+'。';
    el("arWeights").innerHTML=p.scope.map(s=>{
      const r=map.get(s.symbol);
      if(!r)return '<tr data-symbol="'+text(s.symbol)+'"><th>'+text(s.name)+'</th><td>待核</td><td>目标待核</td><td>没有该品种的已核实记录；不推算预算。</td></tr>';
      const b=visibleBasis(p,r),f=r.frozen_plan;
      return '<tr data-symbol="'+text(s.symbol)+'"><th scope="row">'+ResearchLinks.link(s,s.name,state.data.assets)+'<small>'+text(s.symbol)+'</small></th>'+
        '<td class="ar-pair-cell"><strong>'+text(lots(r.signed_lots))+'</strong><small>保证金 '+pc(r.margin_usage_pct)+'</small></td>'+
        '<td class="ar-pair-cell"><strong>'+(f?text(lots(f.target_lots)):r.planUnverified||p.viewState==='review'?'待核':'未冻结')+'</strong><small>'+(f?'目标权重 '+pc(r.next_budget_pct):'无可执行手数')+'</small></td>'+
        '<td class="ar-change"><b>'+text(b.action)+'</b> '+text(b.reason)+'<small class="bi-basis"><strong>定仓与预算依据：</strong>'+text(b.budget)+'</small></td></tr>';
    }).join("");
  }
  function chart(events){
    const box=el("arChart"), pts=events.filter(r=>number(from(r))&&number(to(r)));
    if(!pts.length){box.innerHTML='<p class="ar-empty">该品种暂无可绘制的成交变更；没有记录不等于历史一直空仓。</p>';return}
    const lo=Math.min(0,...pts.flatMap(r=>[from(r),to(r)])),hi=Math.max(0,...pts.flatMap(r=>[from(r),to(r)])),range=hi-lo||1;
    const x=i=>29+(pts.length===1?0.5:i/(pts.length-1))*361, y=v=>132-(v-lo)/range*116;
    // Event time, not calendar time. No bridge across a broken ledger chain.
    let path="";
    pts.forEach((r,i)=>{const continuous=i&&to(pts[i-1])===from(r);path+=continuous?` H${x(i)}`:` M${x(i)},${y(from(r))}`;path+=` V${y(to(r))}`});
    box.innerHTML=`<p class="ar-note">成交事件等距排列 · 手数范围 ${lo} 至 ${hi}，虚线为零仓</p><svg viewBox="0 0 400 148" preserveAspectRatio="none" tabindex="0" role="slider" aria-label="逐笔成交后的多空手数，左右键切换" aria-valuemin="1" aria-valuemax="${pts.length}">
      ${[...new Set([lo,0,hi])].map(v=>`<text x="24" y="${y(v)+3}" text-anchor="end" font-size="10" fill="#587086">${v}</text><line x1="29" x2="390" y1="${y(v)}" y2="${y(v)}" stroke="${v===0?"#93a9ba":"#dce9f2"}" stroke-dasharray="${v===0?"4 3":"2 4"}"/>`).join("")}<path class="ar-chart-path" d="${path}"/>
      <line class="ar-cursor" y1="10" y2="138" stroke="#6e8495" stroke-dasharray="3 3"/><circle class="ar-point" r="4" fill="#246bd8" stroke="white"/></svg>
      <div class="ar-scale"><span>${text(fillDate(pts[0]))}</span><span>${pts.length} 笔</span><span>${text(fillDate(pts.at(-1)))}</span></div><p class="ar-inspect"></p><small>来源：组合模拟成交账本。缺执行日则显示记账日；不补交易、不画目标仓位。</small>`;
    const svg=box.querySelector("svg"),guide=svg.querySelector(".ar-cursor"),dot=svg.querySelector(".ar-point");
    let index=pts.length-1;
    function show(i){
      index=Math.max(0,Math.min(pts.length-1,i));const r=pts[index],cx=x(index),cy=y(to(r));
      guide.setAttribute("x1",cx);guide.setAttribute("x2",cx);dot.setAttribute("cx",cx);dot.setAttribute("cy",cy);
      const msg=`${index+1}/${pts.length} · ${fillDate(r)}${r.execution_date?" 执行":" 记账"} · ${tradeKind(r)} ${lots(from(r))} → ${lots(to(r))} · 账本价 ${n(r.price)}`;
      box.querySelector(".ar-inspect").textContent=msg;svg.setAttribute("aria-valuenow",index+1);svg.setAttribute("aria-valuetext",msg);
    }
    function inspect(e){const rect=svg.getBoundingClientRect();show(Math.round((((e.clientX-rect.left)/rect.width)*400-29)/361*(pts.length-1)))}
    svg.onpointermove=inspect;svg.onpointerdown=inspect;svg.onkeydown=e=>{if(["ArrowLeft","ArrowRight","Home","End"].includes(e.key)){e.preventDefault();show(e.key==="Home"?0:e.key==="End"?pts.length-1:index+(e.key==="ArrowLeft"?-1:1))}};show(index);
  }
  function renderPlan(r,p){
    if(!r){el("arPlan").textContent="当期无该品种持仓快照。";return}
    if(!r.frozen_plan){const b=visibleBasis(p,r);el("arPlan").innerHTML='<p><b>现仓 '+text(lots(r.signed_lots))+' ｜ '+(r.planUnverified||p.viewState==='review'?'下期待核':'下期未冻结')+'</b></p><p>'+text(b.reason)+'</p><p>'+text(b.budget)+'</p><p>有效止损：'+(r.side?n(r.stop_price):'空仓，无持仓止损')+'</p>';return}
    el("arPlan").innerHTML=`<p><b>现仓 ${lots(r.signed_lots)} → 下期 ${lots(r.next_target_lots)}</b> · 信号日 ${text(r.next_signal_date)}</p>
      <p>盯市价 ${n(r.current_price)} · ${text(r.bar_time)}；当前保证金占组合权益 ${pc(r.margin_usage_pct)}。</p>
      <p>${text(r.next_action_reason||"下期原因未留存")}。${r.next_target_lots!==r.signed_lots?"计划成交价：待下次执行，不是当前报价。":"目标不变，无待成交差额。"}</p>
      <p>${r.stop_exit_scheduled?"收盘已确认止损，退出优先于常规权重。":text(budgetText(r.next_sizing_basis))}</p>
      <p><b>有效止损：</b>${r.side?n(r.stop_price):"空仓，无持仓止损"}${r.side?` · 设线 ${text(r.stop_set_date)} · ${text(r.stop_status)}`:""}</p>`;
  }
  function tradeRow(r,stops,prior){
    const kind=tradeKind(r);
    const trigger=r.stop_exit_trigger||(kind==="止损退出"&&r.signal_date?stops.find(s=>s.date===r.signal_date&&s.mode==="close_confirmed_pending_exit"):null);
    const priceBasis=r.fill_basis==="contract_open"?text(r.contract)+" 分月模拟成交价":r.fill_basis==="daily_open"?"模拟开盘价":r.fill_basis==="mark_fallback"?"开盘数据缺失，使用盯市参考价":"账本成交参考价";
    const after=Object.hasOwn(r,"stop_after_fill")?(r.stop_after_fill==null?"无有效线":n(r.stop_after_fill)):"未留存";
    const prev=r.previous_sizing_basis,cur=r.sizing_basis;
    const comparison=prev&&cur?`与上期已执行方案对照：预算占权益 ${pc(prev.budget_pct)} → ${pc(cur.budget_pct)}；每手保证金 ${money(prev.margin_per_lot)} → ${money(cur.margin_per_lot)}；组合权益 ${money(prev.equity)} → ${money(cur.equity)}。`:"";
    const priorText=prior&&number(prior.risk_adjusted_trend)&&number(r.risk_adjusted_trend)?`与上一笔成交所存信号相比：风险调整趋势 ${n(prior.risk_adjusted_trend)} → ${n(r.risk_adjusted_trend)}，噪音比 ${n(prior.noise_ratio)} → ${n(r.noise_ratio)}。这是两次观测，不是单因素归因。`:"";
    return `<details class="ar-event"><summary>${text(fillDate(r))}${r.execution_date?" 执行":" 记账"} · ${kind} · ${lots(from(r))} → ${lots(to(r))} · ${priceBasis} ${n(r.price)}</summary>
      <p><b>信号日 ${text(r.signal_date)}：</b>${text(r.allocation_reason||"原始原因未留存")}。${text(r.strategy_votes?.model?(r.strategy_votes.label||"该盘方法依据未留存"):voteText(r.strategy_votes))}；风险调整趋势 ${n(r.risk_adjusted_trend)}，噪音比 ${n(r.noise_ratio)}。</p>
      <p>${kind==="加仓"?`原仓 ${Math.abs(from(r))} 手，增加到 ${Math.abs(to(r))} 手，同向补 ${Math.abs(to(r))-Math.abs(from(r))} 手。`:""}账本目标权重 ${pc(r.target_weight_pct)}（带方向，按当时版本）。${kind==="止损退出"?"止损指令优先，退出手数不由常规定仓评分决定。":text(budgetText(r.sizing_basis))} ${kind==="止损退出"?"":text(comparison||priorText)}</p>
      <p>开盘核价：${text(BookInspector.auditPrice(r,state.data.assets))}。</p><p>成交前止损线 ${n(r.stop_before_fill)}；成交后止损线 ${after}。${trigger?`触发日 ${text(trigger.date)}，确认收盘 ${n(trigger.confirmed_close)} ${trigger.side>0?"≤":"≥"} 止损线 ${n(trigger.stop_price)}，退出记账价 ${n(r.price)}。`:""}</p></details>`;
  }
  function show(p){
    const symbol=el("arSymbol").value, r=p.positions.find(x=>x.symbol===symbol);selected=symbol;
    renderPlan(r,p);
    if(r){const total=p.strategies?.[0]?.margin_occupied_cny;const note=document.createElement("p");note.className="ar-note";note.textContent="占组合已用保证金的份额："+(number(total)&&total>0&&number(r.margin_occupied_cny)?pc(r.margin_occupied_cny/total*100):"—")+"（与占权益权重不同）。";el("arPlan").append(note)}
    const trades=(archive?.position_changes||p.recent_changes||[]).filter(t=>t.symbol===symbol).slice().sort((a,b)=>String(a.time).localeCompare(String(b.time)));
    const stops=(archive?.stop_events||p.stop_events||[]).filter(s=>s.symbol===symbol);
    const lines=(archive?.stop_line_history||[]).filter(s=>s.symbol===symbol);
    chart(trades);
    const filter=el("arKind").value;
    const visible=trades.filter(t=>filter==="all"||tradeKind(t)===(filter==="add"?"加仓":"止损退出"));
    const previous=new Map(trades.map((t,i)=>[t,trades[i-1]]));
    el("arTrades").innerHTML=visible.length?visible.reverse().map(t=>tradeRow(t,stops,previous.get(t))).join(""):'<p class="ar-empty">当前已加载的账本没有匹配成交。</p>';
    const entries=[
      ...stops.map(s=>({time:s.time,html:`<div class="ar-event"><b>${text(s.date)} · ${s.mode==="close_confirmed_pending_exit"?"收盘触发":s.mode==="intraday_touch_unconfirmed"?"盘中触及，未确认":"历史止损记录"}</b> · 线 ${n(s.stop_price)} / 确认收盘 ${n(s.confirmed_close)} · ${text(s.note)}。</div>`})),
      ...lines.map(s=>({time:s.time,html:`<div class="ar-event"><b>${text(s.date)} · ${s.kind==="trail"?"收紧止损":"设初始线"}</b> · ${s.previous==null?"—":n(s.previous)} → ${n(s.price)}。${s.basis&&number(s.basis.atr14)?`依据 ${text(s.basis.date)} 确认收盘 ${n(s.basis.close)} ${s.side>0?"−":"+"} 2 × ATR14 ${n(s.basis.atr14)} = 候选线 ${n(s.basis.candidate)}。`:"原始收盘或 ATR 未留存。"}</div>`}))
    ].sort((a,b)=>String(b.time).localeCompare(String(a.time)));
    el("arStops").innerHTML=entries.map(x=>x.html).join("")+'<p class="ar-note">旧账本只列已保存的触发记录；未逐次存档的历史止损线不能回填。</p>';
    el("arArchiveStatus").textContent=archive?`完整留存账本 · ${archive.position_changes.length} 笔组合交易`:(error?"完整账本暂不可用":"正在读取完整账本")+" · 暂列最近 "+(p.recent_changes||[]).length+" 笔组合交易";
    el("arRetry").hidden=!error;
  }
  function render(p){
    if(!p?.scope||!p.positions)return;
    archive=p;error=''; // already validated by BookInspector; no second fetch or original-account fallback
    p={...p,scope:inAssetOrder(p.scope),positions:inAssetOrder(p.positions)};
    el('arAccountRule').textContent=p.accountName+'：'+p.accountRule+'。';
    el('arDirectionRule').textContent=p.key==='allocation'?'方向：适配、技术、风险趋势至少两票同向。三票同向系数 1.00；两票同向而另一票中性为 0.80、反向为 0.55。配置系数不是胜率。':
      p.key==='overview_method_v1'?'方向：操作总览通过门槛的适配方法；不把风险调整趋势再当适配方法。':'方向：四个方法至少三票同向才给方向，否则中性。';
    renderWeights(p);const select=el("arSymbol");
    select.innerHTML=p.scope.map(s=>'<option value="'+text(s.symbol)+'">'+text(s.name)+' · '+text(s.symbol)+'</option>').join('');
    if(p.scope.some(s=>s.symbol===selected))select.value=selected;
    select.onchange=()=>show(p);el("arKind").onchange=()=>show(p);el("arRetry").hidden=true;show(p);
    if(p.viewState==='review')el('arArchiveStatus').textContent='此盘回执待核；不推算成交或历史。';
    if(p.viewState==='opening')el('arArchiveStatus').textContent='开户空仓，尚无本盘成交或每日盯市。';
    if(p.viewState==='registered')el('arArchiveStatus').textContent='起始仓登记 · 事后补录，非事前冻结单';
  }
  return {render,planChange};
})();
