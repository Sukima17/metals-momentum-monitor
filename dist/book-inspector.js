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
  let selected='allocation',h,m,problem='正在读取正式回执与完整账本…',onOriginal,request=0,lastToken='',lastH,cache;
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
      if(!b)return k!==keys[0]&&!m.common_start&&(m.status==='review'||(m.status==='awaiting_common_close'&&a.current_equity===a.principal&&!a.positions.length&&!a.plans.length));
      const last=b.daily_history.at(-1);if(!last||last.date!==m.book_day||last.equity!==a.current_equity)return false;
      const pos=b.positions.filter(r=>r.signed_lots), plans=b.positions.filter(r=>r.frozen_plan);
      return pos.length===a.positions.length&&plans.length===a.plans.length&&pos.every(r=>a.positions.some(v=>v.symbol===r.symbol&&v.lots===r.signed_lots))&&plans.every(r=>a.plans.some(v=>v.symbol===r.symbol&&v.target===r.frozen_plan.target_lots&&v.due===r.frozen_plan.execution_date));
    });
  }
  const waiting=k=>k!==keys[0]&&!book(h,k)&&m?.status==='awaiting_common_close';
  function period(){
    const p=byId('biPeriod'),f=byId('biFrom'),t=byId('biTo'),out=byId('biRangeResult'),custom=p.value==='custom';
    f.parentElement.hidden=t.parentElement.hidden=!custom;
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
      const a=receipt(m,k),pos=a.positions,unknown=!book(h,k)&&!waiting(k);
      const old=k===keys[0]?h.strategies?.[0]:null;
      return '<button type="button" class="bi-card" data-book="'+k+'" aria-pressed="'+(k===selected)+'"><b>'+names[i]+'</b><strong>¥'+num(a.current_equity)+'</strong><span>'+esc(rules[i])+'</span><span>'+
        esc(unknown?'持仓待核':waiting(k)?'开户空仓 · 尚未盯市':pos.length+' 个实持 · '+pos.filter(r=>r.lots>0).length+' 多 / '+pos.filter(r=>r.lots<0).length+' 空')+'</span><small>'+
        esc(old?'历史收益 '+pct(m.legacy_return_pct)+' · 保证金 '+num(old.gross_margin_usage_pct,1)+'%':a.plans.length?a.plans.length+' 个已冻结目标':'尚无冻结目标')+'</small>'+
        (old?'<small>名义敞口 '+num(old.gross_exposure_pct,1)+'% · 可用资金 ¥'+num(old.cash_buffer_cny,0)+'</small>':'')+'</button>';
    }).join('');
    el.querySelectorAll('button').forEach(b=>b.onclick=()=>{choose(b.dataset.book);if(selected===keys[0])onOriginal()});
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
    if(r.fill_basis==='contract_open')return '分月开盘参考，非成交回报';
    const bs=(assets||[]).find(a=>a.symbol===r.symbol)?.daily_candles?.filter(b=>b.date===r.execution_date);
    if(bs?.length!==1||!(bs[0].open>0))return '未取得当日主连开盘价';
    return bs[0].open===r.price?'与当日主连开盘一致':'与当日主连开盘 '+num(bs[0].open)+' 不符（保留原账）';
  }
  function child(k){
    const body=byId('biChildCurrent'),b=book(h,k),sc=h?.scope||[],fresh=waiting(k),rows=b?.positions||[];
    if(!h||(!b&&!fresh)){body.textContent=problem||'此账户持仓与冻结回执待核。';return}
    const ordered=sc.map(s=>({s,r:rows.find(r=>r.symbol===s.symbol)}));
    body.innerHTML='<h3>'+names[keys.indexOf(k)]+' · 候选品种当前配置（含空仓）</h3>'+
      note(fresh?'开户资金 1,000 万元，13 个品种均为空仓。这是开户状态，不是历史成交。':'确认收盘 '+b.book_day+'；以下只列该账户实际持仓。')+
      table(['品种','已成交持仓','保证金占权益','持仓浮盈亏（元）','开仓价','收盘止损线'],ordered.map(({s,r})=>[s.name,lots(fresh?0:r?.signed_lots),fresh?'0.0%':Number.isFinite(r?.margin_usage_pct)?num(r.margin_usage_pct,1)+'%':'—',r?.signed_lots?num(r.unrealized_cny):'—',r?.signed_lots?num(r.entry_price):'—',r?.signed_lots?num(r.stop_price):'—']))+
      '<h3 id="biChildPlans">当前持仓与下期调仓</h3>'+
      (!rows.some(r=>r.frozen_plan)?note(fresh?'尚未冻结目标。最早 '+m.earliest_signal_day+' 收盘冻结，最早 '+m.earliest_execution_day+' 执行；不补历史成交。':'未见冻结目标，不等于计划清仓。'):
      note(freezeStamp(b))+table(['品种','实际持仓 → 冻结目标','计划动作','冻结依据'],ordered.map(({s,r})=>{
        const f=r?.frozen_plan,delta=f?Math.abs(f.target_lots-r.signed_lots):0;return [s.name,lots(r?.signed_lots)+' → '+(f?lots(f.target_lots):'未冻结'),f?action(r.signed_lots,f.target_lots)+(delta?' '+delta+' 手':''):'—',frozenWhy(k,r)];
      })));
  }
  function dayPanel(k){
    const el=byId(k===keys[0]?'biOriginalDay':'biChildDay'),b=book(h,k);
    el.innerHTML='';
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
    byId('bookStrip').hidden=solo;byId('allocationPaperPanel').hidden=!orig;byId('biChildPanel').hidden=solo||orig;
    if(!solo){cards();if(!orig)child(k);dayPanel(k)}
  }
  function bind(p,orig){
    onOriginal=orig;
    document.querySelectorAll('.paper-tab').forEach(b=>b.onclick=()=>{choose(b.dataset.paperTab);if(selected===keys[0])onOriginal()});
    document.querySelectorAll('[data-book-jump]').forEach(b=>b.onclick=()=>{
      const id=(selected===keys[0]?['biOriginalConfig','arWeightTime','biOriginalDay']:['biChildCurrent','biChildPlans','biChildDay'])[Number(b.dataset.bookJump)];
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
  return {bind,archive,daily,compare,validPair,keys,action,frozenWhy,freezeStamp,auditPrice};
})();
if(typeof module!=='undefined')module.exports=BookInspector;
