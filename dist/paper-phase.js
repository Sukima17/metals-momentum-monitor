/* This component only lives inside the simulated-account panel. No signal or order generation. */
const PaperPhase=(()=>{
  const el=id=>document.getElementById(id),esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const n=v=>Number.isFinite(v)?v.toLocaleString('zh-CN',{maximumFractionDigits:2}):'待核',lots=q=>!Number.isInteger(q)?'未冻结':q===0?'空仓':(q>0?'多 ':'空 ')+Math.abs(q)+' 手';
  const table=(heads,rows,empty)=>!rows.length?'<p>'+esc(empty)+'</p>':'<div class="table-scroll"><table class="position-table"><thead><tr>'+heads.map(h=>'<th>'+esc(h)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(c=>'<td>'+esc(c)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
  let version='',cached=null,chosen='portfolio';
  function render(data){
    const p=data.paper_trading;if(!p)return false;
    const active=p.phase==='delivery_month',host=el('fundedMonthPaper'),panel=el('paper'),stamp=p.updated_at;
    el('paperPhase').innerHTML=active?'<b>正式账本 · 分月阶段</b><span>自 '+esc(p.phase_date)+' 收盘承接各账户权益。仅分月模拟成交计入持仓及净盈亏。</span>':
      '<b>正式账本 · 主连阶段</b><span>当前持仓和净值继续取原账。21 个账户同日核齐后才切换；分月试算不计入正式收益。</span>';
    if(version!==stamp){
      version=stamp;cached=null;el('phaseAudit').textContent='正在核验版本…';
      fetch('phase-audit.json?v='+encodeURIComponent(stamp),{cache:'no-store'}).then(r=>{if(!r.ok)throw Error();return r.json()}).then(a=>{
        if(version!==stamp)return;if(a.source_time!==stamp)throw Error();
        el('phaseAudit').textContent=active?'切换不算成交或盈亏；旧仓按原样封存，不追认历史月份。':
          (a.issues?.length?a.issues.join('；'):'已核齐，等待有效封存。')+'。检查截至 '+stamp;
      }).catch(()=>{if(version===stamp)el('phaseAudit').textContent='本次快照无匹配的交接报告；不据此认定已经切账。'});
    }
    host.hidden=!active;if(!active)return false;
    for(const link of document.querySelectorAll('a[href="#allocationReview"]'))link.setAttribute('href','#fundedMonthPaper');
    if(location.hash==='#allocationReview')host.scrollIntoView();
    for(const child of panel.children)if(!['paperPhase','paperPhaseDetails','fundedMonthPaper'].includes(child.id))child.hidden=true;
    const paint=()=>{
      const h=cached;if(!h)return;
      const b=chosen==='portfolio'?h.portfolio_book:h.individual_books[chosen],q=chosen==='portfolio'?p.positions:[p.individual_forced.accounts.find(a=>a.symbol===chosen+'0')];
      const opts=[['portfolio','1,000 万择优组合'],...p.individual_forced.accounts.map(a=>[a.symbol.slice(0,-1),a.asset+' · 独立盘'])];
      const ret=b.valid?(b.equity/b.initial-1)*100:null;
      const original=h.original_capital?.[chosen],total=b.valid&&original>0?(b.equity/original-1)*100:null;
      host.innerHTML='<h2>模拟盘持仓与变化</h2><label>账户 <select id="phaseAccount">'+opts.map(([k,name])=>'<option value="'+esc(k)+'" '+(k===chosen?'selected':'')+'>'+esc(name)+'</option>').join('')+'</select></label>'+
        '<p>收盘核算：'+esc(stamp)+'；阶段期初 '+n(b.initial)+' 元，当前权益 '+(b.valid?n(b.equity):'估值待核')+' 元；阶段净收益 '+(b.valid?n(b.equity-b.initial)+' 元（'+n(ret)+'%）':'待核')+'。</p>'+
        '<p>自原账户成立累计净收益：'+(Number.isFinite(total)?n(b.equity-original)+' 元（'+n(total)+'%）':'待核')+'；包含切换前已核实的损益，不叠加研究账收益。</p>'+
        table(['品种','实际月份／手数','下期冻结月份／手数','保证金占权益','成交均价','市值盯市价','持仓浮盈亏（元）','收盘止损线','冻结依据'],q.map(r=>[r.asset,(r.contract||'—')+' / '+lots(r.signed_lots),r.frozen_plan?r.frozen_plan.contract+' / '+lots(r.frozen_plan.target_lots):'未冻结',Number.isFinite(r.margin_usage_pct)?n(r.margin_usage_pct)+'%':'待核',n(r.entry_price),n(r.current_price),n(r.holding_pnl_cny),r.stop_price==null?'—':n(r.stop_price),r.next_action_reason]),'暂无持仓记录')+
        '<h3>移仓登记</h3><p>平旧和开新各收万 1.2、各计 1 跳滑点，已计入净收益；月份价差不额外记盈亏。</p>'+
        table(['日期','旧 → 新','原手 → 新手','平旧／开新价','双腿手续费（元）','双腿滑点（元）','原因'],[...b.rolls].reverse().map(r=>[r.date,r.old+' → '+r.new,lots(r.old_lots)+' → '+lots(r.new_lots),n(r.old_fill)+' / '+n(r.new_fill),n(r.fee),n(r.slippage),r.reason]),'尚无实际双腿移仓。')+
        '<h3>成交、等待与止损</h3>'+table(['交易日','月份','操作','手数变动','成交价','手续费','滑点','原因'],[...b.fills].reverse().map(f=>[f.date,f.contract,f.action,f.change,n(f.fill),n(f.fee),n(f.slippage),f.reason]),'尚无分月成交。')+
        table(['应执行日','状态','原月 → 目标月','原因'],[...b.waits].reverse().map(w=>[w.date,w.status,(w.old||'—')+' → '+(w.new||'—'),w.reason]),'无等待记录。')+
        table(['止损确认日','月份','收盘','当时止损线'],[...b.stops].reverse().map(s=>[s.date,s.contract,n(s.close),n(s.line)]),'无收盘止损记录。')+
        '<details><summary>阶段逐日权益</summary>'+table(['收盘日','权益（元）'],[...b.curve].reverse().map(c=>[c.date,n(c.equity)]),'暂无')+'</details>'+
        '<p><a href="paper-history.json" download>下载本阶段账本</a> · <a href="paper-history-legacy.json" download>下载封存的完整旧账</a></p>';
      el('phaseAccount').onchange=e=>{chosen=e.target.value;paint()};
    };
    if(cached){paint();return true}
    host.textContent='载入该版本的分月实账…';
    fetch('paper-history.json?v='+encodeURIComponent(stamp),{cache:'no-store'}).then(r=>{if(!r.ok)throw Error();return r.json()}).then(h=>{
      if(version!==stamp)return;if(h.phase!=='delivery_month'||h.updated_at!==stamp||h.started_at!==p.started_at)throw Error();
      cached=h;paint();
    }).catch(()=>{if(version===stamp)host.textContent='账本版本不匹配，未展示旧仓或试算数据。'});
    return true;
  }
  return {render};
})();
