/* Read-only views. No scan, account writes, trial orders or inferred executions. */
const BookInspector=(()=>{
  const keys=['allocation','overview_method_v1','overview_four_v1'];
  const names=['原择优盘','总览适配盘','四法共识盘'];
  const rules=['原三票 · 保留末项除波动率','总览适配方法 · 无末项除法','四法至少三票同向 · 无末项除法'];
  const byId=id=>document.getElementById(id);
  const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const num=(v,n=2)=>Number.isFinite(v)?v.toLocaleString('zh-CN',{minimumFractionDigits:n,maximumFractionDigits:n}):'—';
  const pct=v=>Number.isFinite(v)?(v>0?'+':'')+num(v)+'%':'—';
  const lots=v=>Number.isInteger(v)?(v===0?'空仓':(v>0?'多 ':'空 ')+Math.abs(v)+' 手'):'待核';
  const day=v=>typeof v==='string'&&/^\d{4}-\d\d-\d\d$/.test(v);
  const action=(a,b)=>!Number.isInteger(a)||!Number.isInteger(b)?'待核':a===b?'不变':a*b<0?'换向':!b?'平仓':(a?(Math.abs(b)>Math.abs(a)?'加':'减'):'开')+(b>0?'多':'空');
  const table=(heads,rows)=>'<div class="bi-scroll" tabindex="0"><table><thead><tr>'+heads.map(v=>'<th scope="col">'+esc(v)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr>'+r.map(c=>'<td>'+esc(c)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
  const note=t=>'<p class="bi-note">'+esc(t)+'</p>';
  const book=(h,k)=>k==='allocation'?h:h?.selective_challengers?.[k];
  const receipt=(m,k)=>m?.accounts?.[k==='allocation'?'original':k];
  const eventDay=r=>r.execution_date||String(r.time||'').slice(0,10);
  function daily(b,dt){
    if(!b||!day(dt)||dt>b.book_day||!b.daily_history?.some(r=>r.date===dt))return null;
    const all=b.position_changes, held=new Map(b.positions.map(r=>[r.symbol,r.signed_lots]));
    if(!Array.isArray(all)||all.length!==b.history_count||
       all.some(r=>!day(eventDay(r))||!held.has(r.symbol)||!Number.isInteger(r.from_lots)||!Number.isInteger(r.to_lots)))return null;
    // The archive is newest first. Stable sorting keeps the writer's order for equal stamps.
    const stream=all.slice().sort((a,b)=>eventDay(b).localeCompare(eventDay(a))||String(b.time).localeCompare(String(a.time)));
    if(all.length>=3000&&dt<=eventDay(stream.at(-1)))return null;
    const fills=stream.filter(r=>eventDay(r)===dt);
    const rewind=r=>held.set(r.symbol,held.get(r.symbol)===r.to_lots?r.from_lots:null);
    for(const r of stream)if(eventDay(r)>dt)rewind(r);
    const close=new Map(held);
    for(const r of fills)rewind(r);
    return {close,open:held,fills:fills.slice().reverse()};
  }
  // Inclusive trading-day P&L, opening equity is the preceding common close. The
  // launch close itself is a baseline, never a fictitious first day's earnings.
  function compare(h,m,from,to){
    if(!day(from)||!day(to)||from>to)return {error:'请选择有效的起止日期。'};
    if(!m.common_start)return {error:'两新盘还没有共同收盘记录，暂无同期收益。'};
    if(!day(m.comparison_day)||m.comparison_day!==m.book_day||h.book_day!==m.book_day||m.status==='review')return {error:'共同收盘日待核。'};
    const dates=h.daily_history.map(r=>r.date).filter(d=>d>=m.common_start&&d<=m.comparison_day).sort();
    const inRange=dates.filter(d=>d>=from&&d<=to);
    if(!inRange.length)return {error:'区间内没有三盘共同盯市日。'};
    if(dates[0]!==m.common_start&&inRange[0]===dates[0])return {error:'区间期初的共同收盘权益未留存，不缩短区间计算。'};
    const i=dates.indexOf(inRange[0]), start=dates[Math.max(0,i-1)],end=inRange.at(-1);
    const required=[...new Set([start,...inRange])], rows=[];
    for(const k of keys){
      const records=book(h,k)?.daily_history||[], eq=new Map();
      for(const r of records){if(eq.has(r.date))return {error:'发现重复估值日，待核。'};eq.set(r.date,r.equity)}
      if(!required.every(d=>Number.isFinite(eq.get(d))&&eq.get(d)>0))return {error:'所选区间有账户缺收盘权益，不跨缺口比较。'};
      const a=eq.get(start),z=eq.get(end);
      rows.push({a,z,pnl:z-a,pct:100*(z/a-1)});
    }
    return {start,end,rows};
  }
  let selected='allocation',h,m,problem='正在读取正式回执与完整账本…',renderAccount,request=0,lastToken='',lastH,cache;
  const selection=new Map();
  function archive(p){
    const key=[p.book_day,p.updated_at,p.frozen_at,p.history_count].join('|');
    if(!cache||key!==lastH){
      lastH=key;
      const url=new URL(p.history_url||'paper-history.json',location.href);url.searchParams.set('v',key);
      cache=fetch(url,{cache:'no-store'}).then(r=>{if(!r.ok)throw Error();return r.json()}).then(d=>{
        if(d.updated_at!==p.updated_at||d.book_day!==p.book_day||d.mode!==p.mode||d.frozen_at!==p.frozen_at||!Array.isArray(d.position_changes))throw Error();
        return d;
      }).catch(e=>{if(key===lastH)cache=null;throw e});
    }
    return cache;
  }
  function validPair(h,m){
    if(m.version!==1||h.book_day!==m.book_day||h.daily_history.at(-1)?.date!==m.book_day)return false;
    return keys.every(k=>{
      const b=book(h,k),a=receipt(m,k);
      if(!a)return false;
      if(!b&&m.registration&&k!==keys[0]){
        const w=m.registration.balances?.[k];
        return !!w&&m.status==='awaiting_common_close'&&!m.common_start&&m.registration.signal_day===h.book_day&&
          a.as_of===m.registration.trading_day&&w.equity===a.current_equity&&!a.plans.length&&
          a.positions.length===Object.keys(w.positions).length&&w.change_history.length===a.positions.length&&
          a.positions.every(p=>w.positions[p.symbol]===p.lots&&w.change_history.some(c=>c.symbol===p.symbol&&c.to_lots===p.lots&&c.initial_balance&&c.price>0));
      }
      if(!b)return k!==keys[0]&&!m.common_start&&(m.status==='review'||(m.status==='awaiting_common_close'&&a.current_equity===a.principal&&!a.positions.length&&!a.plans.length));
      const last=b.daily_history.at(-1);if(!last||last.date!==m.book_day||last.equity!==a.current_equity)return false;
      const pos=b.positions.filter(r=>r.signed_lots), plans=b.positions.filter(r=>r.frozen_plan);
      return pos.length===a.positions.length&&plans.length===a.plans.length&&pos.every(r=>a.positions.some(v=>v.symbol===r.symbol&&v.lots===r.signed_lots))&&plans.every(r=>a.plans.some(v=>v.symbol===r.symbol&&v.target===r.frozen_plan.target_lots&&v.due===r.frozen_plan.execution_date));
    });
  }
  const waiting=k=>k!==keys[0]&&!book(h,k)&&m?.status==='awaiting_common_close';
  function openingView(manifest,key){
    const record=manifest.registration,rows=record?.accounts?.[key];
    if(!rows||key===keys[0]||manifest.status!=='awaiting_common_close'||manifest.book_day!==record.signal_day)return null;
    const wallet=record.balances[key],filled=wallet.change_history;
    const costs=filled.reduce((sum,row)=>sum+row.costs_cny,0),net=wallet.equity;
    const positions=filled.map(row=>{
      const signed=wallet.positions[row.symbol],size=Math.abs(signed),notional=size*row.price*row.multiplier,margin=notional*row.margin_rate;
      return {symbol:row.symbol,asset:row.asset,asset_id:row.asset_id,side:Math.sign(signed),signed_lots:signed,lots:size,
        book_entry_price:row.price,entry_price:row.price,current_price:row.price,entry_time:row.reference_at,allocation_reason:row.allocation_reason,
        notional_cny:notional,notional_exposure_pct:notional/net*100,margin_rate_pct:row.margin_rate*100,
        margin_occupied_cny:margin,margin_usage_pct:margin/net*100,stop_price:row.stop_price,stop_set_date:row.signal_date,
        stop_distance_pct:(row.stop_price/row.price-1)*100,stop_risk_cny:Math.max(0,row.stop_price-row.price)*row.multiplier*size,
        stop_status:'初始线 · 待收盘',historical_pnl_cny:-row.costs_cny,history_started_at:record.trading_day,
        initial_entry:row,unrealized_cny:0,unrealized_pct:0};
    });
    return {positions,changes:filled,costs,net};
  }
  function initialTable(manifest){
    const record=manifest?.registration,period=manifest?.initial_period;
    if(!record&&!period)return '';
    const portfolio=key=>period?period[key].entries:record.balances[key].change_history;
    const home=portfolio(keys[1]),four=portfolio(keys[2]);
    const rows=home.map(entry=>{
      const other=four.find(row=>row.symbol===entry.symbol);
      return [entry.asset,entry.fill_basis==='retrospective_open'?'12/14 21:00 夜盘 · 事后补录':'12/15 09:00 日盘 · 事后补录',
        num(entry.price),
        lots(entry.target_lots??entry.to_lots),other?lots(other.target_lots??other.to_lots):'空仓'];
    });
    const headline=period?'起始段扣费收益（不计入前向）｜'+keys.slice(1).map((key,index)=>names[index+1]+' '+pct(period[key].return_pct)+' · ¥'+num(period[key].pnl)).join('　'):
      '12 月 15 日模拟起始仓已登记｜夜盘事后补录，日盘以当日开盘价核账。收盘前仅列已核成本，不估算当日收益。';
    const costs=keys.slice(1).map((key,index)=>names[index+1]+' ¥'+num(portfolio(key).reduce((total,row)=>total+(row.costs_cny||0),0))).join('，');
    return '<p class="bi-note"><strong>'+esc(headline)+'</strong></p><details'+(period?'':' open')+'><summary>起始仓明细 · 与前向收益分开</summary>'+
      table(['品种','开盘口径','主连参考价','总览适配盘','四法共识盘'],rows)+note('登记时间 '+(record?.registered_at||period[keys[1]].registered_at)+'。手数来自 12 月 14 日收盘研究快照，非当晚事前冻结单。两新盘各 1,000 万元；已核开仓成本（含一跳滑点）：'+costs+'。')+
      note('起始段截至 12 月 15 日收盘。此后仓位延续，三盘从该收盘权益起算前向收益、回撤和换手。原盘历史不变。')+'</details>';
  }
  function period(){
    const p=byId('biPeriod'),f=byId('biFrom'),t=byId('biTo'),out=byId('biRangeResult'),custom=p.value==='custom';
    f.parentElement.hidden=t.parentElement.hidden=!custom;
    byId('initialBalances').innerHTML=initialTable(m);
    if(!m){out.textContent=problem;return}
    const latest=m.comparison_day||m.book_day;
    if(!custom||!t.value){
      const dt=new Date(latest+'T00:00:00Z');if(!['all','custom'].includes(p.value))dt.setUTCDate(dt.getUTCDate()-Number(p.value)+1);
      t.value=latest;f.value=p.value==='all'||p.value==='custom'?(m.common_start||latest):dt.toISOString().slice(0,10);
    }
    t.max=f.max=latest;
    const r=compare(h,m,f.value,t.value);
    out.innerHTML=note(r.error||('实际比较：'+r.start+' 收盘 → '+r.end+' 收盘（已扣手续费与滑点）。'))+
      table(['指标',...names],[['区间扣费收益率',...keys.map((_,i)=>pct(r.rows?.[i].pct))],['区间盈亏（元）',...keys.map((_,i)=>num(r.rows?.[i].pnl))],['期初权益（元）',...keys.map((_,i)=>num(r.rows?.[i].a))],['期末权益（元）',...keys.map((_,i)=>num(r.rows?.[i].z))]])+
      note('原盘成立以来 '+pct(m.legacy_return_pct)+' 单列，不与新盘开户本金或未起算收益比较。');
    if(r.error&&p.value!=='all'&&day(f.value)&&day(t.value)&&f.value<=t.value){
      const rows=h.daily_history.slice().sort((a,b)=>a.date.localeCompare(b.date)),i=rows.findIndex(v=>v.date>=f.value&&v.date<=t.value);
      if(i>=0){
        const sub=rows.slice(i).filter(v=>v.date<=t.value),a=i?rows[i-1].equity:rows[i].equity-rows[i].daily_pnl,z=sub.at(-1).equity;
        if(Number.isFinite(a)&&a>0&&sub.every(v=>Number.isFinite(v.equity)))out.insertAdjacentHTML('beforeend',note('单盘参考（不作三盘对比）：原盘 '+sub[0].date+' 至 '+sub.at(-1).date+' 已记扣费收益 '+pct((z/a-1)*100)+'；该区间起始日盈亏计入。'));
      }
    }
  }
  function cards(){
    const el=byId('biCards');
    if(!m){el.textContent=problem;return}
    el.innerHTML=keys.map((k,i)=>{
      const a=receipt(m,k),pos=a.positions,unknown=!book(h,k)&&!waiting(k),opening=openingView(m,k);
      if(opening)return '<button type="button" class="bi-card" data-book="'+k+'" aria-pressed="'+(k===selected)+'"><b>'+names[i]+'</b><strong>¥'+num(opening.net)+'</strong><span>'+esc(rules[i])+'</span><span>起始仓 · 事后补录 '+opening.positions.length+' 空</span><small>本金扣开仓成本 ¥'+num(opening.costs)+'，尚未盯市</small><small>前向收益从 15 日收盘起算</small></button>';
      const old=k===keys[0]?h.strategies?.[0]:null,b=book(h,k);
      const sum=field=>waiting(k)?0:b?.positions?.length===h.scope.length&&b.positions.every(r=>Number.isFinite(r[field]))?b.positions.reduce((v,r)=>v+r[field],0):null;
      const margin=sum('margin_usage_pct'),expo=sum('notional_exposure_pct'),used=sum('margin_occupied_cny');
      const cash=Number.isFinite(a.current_equity)&&Number.isFinite(used)?a.current_equity-used:null;
      return '<button type="button" class="bi-card" data-book="'+k+'" aria-pressed="'+(k===selected)+'"><b>'+names[i]+'</b><strong>¥'+num(a.current_equity)+'</strong><span>'+esc(rules[i])+'</span><span>'+
        esc(unknown?'持仓待核':waiting(k)?'开户空仓 · 尚未盯市':pos.length+' 个实持 · '+pos.filter(r=>r.lots>0).length+' 多 / '+pos.filter(r=>r.lots<0).length+' 空')+'</span><small>'+
        esc((old?'历史收益 '+pct(m.legacy_return_pct):a.metrics?'前向收益 '+pct(a.metrics.return_pct):'收益未起算')+' · 保证金 '+pct(old?.gross_margin_usage_pct??margin))+'</small>'+
        '<small>名义敞口 '+pct(old?.gross_exposure_pct??expo)+' · 可用资金 ¥'+num(old?.cash_buffer_cny??cash,0)+'</small><small>'+
        esc(a.plans.length?a.plans.length+' 个冻结目标（非成交）':'无已核实冻结目标')+'</small></button>';
    }).join('');
    el.querySelectorAll('button').forEach(b=>b.onclick=()=>{choose(b.dataset.book)});
  }
  function frozenWhy(k,r){
    const f=r?.frozen_plan;if(!f||!Number.isInteger(f.target_lots))return '目标未冻结';
    const v=f.votes||{},cause=(f.reason||'').split('；').filter(x=>!x.includes('近月月差')).join('；');
    if(!f.target_lots&&r.stop_exit_scheduled===true)return '收盘确认触发止损，下一可交易开盘退出';
    const sign=n=>n===1?'多':n===-1?'空':'中性';let vote='';
    if(k===keys[0]){
      const a=[v.method,v.technical,v.trend],ns=['适配','技术','风险趋势'];
      if(!a.every(n=>[-1,0,1].includes(n)))vote='三项分票未留存';
      else if(a.every(n=>n===a[0])&&a[0])vote='三票同'+sign(a[0]);
      else if(a[1]&&a[1]===a[2]&&!a[0])vote='技术和风险趋势同'+sign(a[1])+'，适配方法中性';
      else if(a[1]&&!a[0]&&!a[2])vote='仅技术票偏'+sign(a[1])+'，其余两票中性';
      else vote=a.map((n,i)=>ns[i]+sign(n)).join('、');
    }else if(v.model===k&&v.day===f.signal_date&&[-1,0,1].includes(v.side)){
      vote=k===keys[1]?(v.label||'适配方法')+'：'+(v.side?'偏'+sign(v.side):'中性／无方向'):v.label||'四法票数未留存';
    }else vote='该盘冻结方向依据未留存';
    const rank=cause.match(/未进入前\s*(\d+)/);
    if(rank)return vote+'；配置评分未进前 '+rank[1]+(r.signed_lots&&!f.target_lots&&r.stop_exit_scheduled===false?'，不是反手或止损':'');
    if(cause.includes('未取得两票'))return vote+'，未凑够两票同向';
    if(cause.includes('1手')||cause.includes('1 手'))return vote+'；'+cause.split('；').at(-1);
    return vote;
  }
  function freezeStamp(b){
    const fs=(b?.positions||[]).map(r=>r.frozen_plan).filter(Boolean);
    if(!fs.length)return '下期目标尚未冻结；不能据此认定将开仓或清仓。';
    const times=[...new Set(fs.map(f=>f.recorded_at||b.frozen_at||'未留存'))],ds=[...new Set(fs.map(f=>f.execution_date||'待核'))];
    return '冻结时间（北京时间）：'+times.map(s=>s.replace('T',' ').replace('+08:00','')).join('、')+'｜目标交易日：'+ds.join('、')+'。各品种在下一可交易开盘按冻结目标模拟执行；本表不是已成交记录。';
  }
  function auditPrice(r,assets){
    if(!day(r.execution_date))return '未留执行日，不能核对开盘';
    if(r.initial_balance)return (r.fill_basis==='retrospective_open'?'12/14 夜盘':'12/15 日盘')+'主连开盘 · 事后补录';
    if(r.fill_basis==='contract_open')return '分月开盘参考，非成交回报';
    const bs=(assets||[]).find(a=>a.symbol===r.symbol)?.daily_candles?.filter(b=>b.date===r.execution_date);
    if(bs?.length!==1||!(bs[0].open>0))return '未取得当日主连开盘价';
    return bs[0].open===r.price?'与当日主连开盘一致':'与当日主连开盘 '+num(bs[0].open)+' 不符（保留原账）';
  }
  // Only the candidate universe is shared. All position, plan, sizing and history fields belong to this wallet.
  function accountView(k,h,m){
    const b=book(h,k),a=receipt(m,k),start=!b&&k!==keys[0]&&m.status==='awaiting_common_close';
    const review=(!b&&!start)||(k!==keys[0]&&m.status==='review');
    const stamp=b?.frozen_at||null,dt=b?.book_day||m.book_day;
    const state=review?'review':start?'opening':'active';
    const view={...b,key:k,accountName:names[keys.indexOf(k)],viewState:state,scope:h.scope,
      freeze_status:review?'review':b?.freeze_status||(stamp?'frozen':'no_frozen_target'),
      frozen_at:stamp,book_day:dt,next_session:b?.next_session||DecisionDates.next(dt),
      initial_cash:a.principal,accountEquity:a.current_equity,
      position_changes:b?.position_changes||[],recent_changes:b?.position_changes||[],history_count:b?.history_count||0,
      daily_history:b?.daily_history||[],accountRule:rules[keys.indexOf(k)]};
    const late=h.book_day===dt&&h.freeze_status==='no_frozen_target'&&Date.parse(h.mark_recorded_at)>=DecisionDates.cutoff(dt);
    view.planNote=review?'账户回执待核，不推算手数或预算。':start?'两新盘未共同起算：需同日原盘按时冻结，并且两套方法均取得完整同日凭据。'+(late?'本日盯市已过冻结窗口。':'')+'开户空仓，不补历史交易。':
      late?'本日盯市已过冻结窗口；下一交易时段沿用原仓，不发调仓指令。':
      stamp?'本品种缺可核验的同日冻结单，不使用试算数。':'未见按时冻结的目标；下一交易时段无可执行调仓。';
    const opening=start?openingView(m,k):null;
    if(opening)Object.assign(view,{viewState:'registered',book_day:m.registration.trading_day,
      accountEquity:opening.net,next_session:DecisionDates.next(m.registration.trading_day),
      position_changes:opening.changes,recent_changes:opening.changes,history_count:opening.changes.length,
      planNote:'前向收益未共同起算。15 日模拟起始仓为事后补录，按开盘价列示，尚未盯市。下期调仓等收盘确认。'});
    if(m.initial_period?.[k])view.accountRule+=' · 账户权益历史含起始段，前向收益另见上方同期比较';
    view.recent_changes=view.recent_changes.map(r=>r.initial_balance?{...r,action:'模拟起始仓'}:r);
    const by=new Map((opening?.positions||b?.positions||[]).map(x=>[x.symbol,x]));
    view.positions=h.scope.flatMap(s=>{
      let r=by.get(s.symbol);if(!r&&!start)return [];
      r=r||{symbol:s.symbol,asset:s.name,asset_id:s.id,signed_lots:0,lots:0,side:0,margin_usage_pct:0,margin_occupied_cny:0,notional_cny:0};
      const f=r.frozen_plan,n=review?null:DecisionDates.target(f,view,dt),ok=Number.isInteger(n);
      return [{...r,planUnverified:Boolean(f&&!ok),frozen_plan:ok?f:null,next_target_lots:ok?n:null,next_signal_date:ok?f.signal_date:null,
        next_budget_pct:ok&&Number.isFinite(f.target_weight)?Math.abs(f.target_weight)*100:null,
        next_action_reason:ok?f.reason:null,next_sizing_basis:ok?f.sizing_basis:null,stop_exit_scheduled:ok&&r.stop_exit_scheduled===true}];
    });
    return view;
  }
  function dayPanel(k){
    const el=byId('biOriginalDay'),b=book(h,k);
    el.innerHTML='';
    const opening=openingView(m,k);
    if(opening){el.innerHTML=note('2026-12-15 · 起始登记，未出收盘权益。')+table(['品种','记录','手数','开盘价','成本（元）'],opening.changes.map(row=>[row.asset,'事后补录',lots(row.to_lots),num(row.price),num(row.costs_cny)]));return}
    if(!b){el.innerHTML+=note(waiting(k)?'尚无首个盯市日，没有成交记录。':problem||'本账户账本待核。');return}
    const dates=b.daily_history.map(r=>r.date).filter(day).sort().reverse();
    if(!dates.length){el.innerHTML+=note('暂无正式盯市记录。');return}
    const remembered=selection.get(k),dt=dates.includes(remembered)?remembered:dates[0];
    el.innerHTML+='<label>查看确认日 <select aria-label="查看确认日">'+dates.map(d=>'<option'+(dt===d?' selected':'')+'>'+d+'</option>').join('')+'</select></label>';
    el.querySelector('select').onchange=e=>{selection.set(k,e.target.value);dayPanel(k)};
    const info=daily(b,dt),mark=b.daily_history.find(d=>d.date===dt);
    if(!info){el.insertAdjacentHTML('beforeend',note('缺少可核验的完整流水，不推算持仓。'));return}
    const count=info.fills.length;
    const content=note(dt+' · 收盘权益 ¥'+num(mark.equity)+' · 当日盈亏 ¥'+num(mark.daily_pnl)+' · 已记变动 '+count+' 笔。冻结计划不在此列。')+
      note('当日收盘实持：'+(h.scope.filter(s=>info.close.get(s.symbol)!==0).map(s=>s.name+' '+lots(info.close.get(s.symbol))).join('、')||'空仓')+'。')+
      (count?table(['品种','日期口径','从 → 至','账本参考价','开盘核价','成本（元）','依据'],info.fills.map(r=>[r.asset||r.symbol,r.execution_date?'执行日':'旧账记账日',lots(r.from_lots)+' → '+lots(r.to_lots),num(r.price),auditPrice(r,state.data.assets),num(r.costs_cny),r.allocation_reason||r.reason])):note('当日无已记成交。'));
    el.insertAdjacentHTML('beforeend',content);
  }
  function choose(k){
    if(k!=='individual'&&!keys.includes(k))return;
    selected=k;const solo=k==='individual',orig=k===keys[0];
    document.querySelectorAll('.paper-tab').forEach(b=>{const active=b.dataset.paperTab===k;b.classList.toggle('active',active);b.setAttribute('aria-pressed',String(active))});
    byId('individualPaperPanel').hidden=!solo;byId('paperReturns').hidden=!solo;
    // The legacy freshness strip only covers the incumbent and the 20 individual accounts.
    byId('paperFreshness').hidden=!solo&&!orig;
    byId('bookStrip').hidden=solo;const panel=byId('allocationPaperPanel');panel.hidden=solo||!h||!m;
    if(!solo){cards();if(h&&m){const view=accountView(k,h,m);panel.dataset.account=k;renderAccount(view);dayPanel(k);
      byId('paperTime').textContent=view.accountName+' · '+(view.viewState==='registered'?'12 月 15 日起始登记 · 待收盘':view.viewState==='opening'?'开户待共同起算':view.viewState==='review'?'账期或冻结回执待核':'正式盯市 '+view.book_day);
    }}else if(h){byId('paperTime').textContent='逐品种进攻盘 · 账本确认日 '+h.book_day}
  }
  function bind(p,render){
    renderAccount=render;
    document.querySelectorAll('.paper-tab').forEach(b=>b.onclick=()=>{choose(b.dataset.paperTab)});
    document.querySelectorAll('[data-book-jump]').forEach(b=>b.onclick=()=>{
      const id=['biOriginalConfig','arWeightTime','biOriginalDay'][Number(b.dataset.bookJump)];
      const target=byId(id);if(target?.parentElement.tagName==='DETAILS')target.parentElement.open=true;target?.scrollIntoView({block:'start'});
    });
    ['biPeriod','biFrom','biTo'].forEach(id=>byId(id).onchange=period);
    const token=[p.book_day,p.updated_at,p.frozen_at,p.history_count].join('|');
    if(lastToken!==token){h=m=null;problem='正在核对账本…';lastToken=token}
    choose(selected);period();
    const seq=++request;
    Promise.all([archive(p),window.SelectiveForward.read()]).then(([hist,manifest])=>{
      if(seq!==request)return;
      if(!validPair(hist,manifest))throw Error();
      h=hist;m=manifest;problem='';choose(selected);period();
    }).catch(()=>{if(seq===request){h=m=null;cache=null;problem='回执与账本不全或非同一版本，请重新读取快照。';choose(selected);period()}});
  }
  return {bind,accountView,archive,daily,compare,validPair,keys,action,frozenWhy,freezeStamp,auditPrice,initialTable};
})();
if(typeof module!=='undefined')module.exports=BookInspector;
