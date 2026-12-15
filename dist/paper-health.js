/* Read-only projection: never infer a fill or a zero P&L from a frozen order. */
const PaperHealth=(()=>{
  const e=s=>String(s??'待核').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const lots=n=>!Number.isInteger(n)?'待核':n===0?'空仓':(n>0?'多':'空')+Math.abs(n)+'手';
  function html(data,proof){
    const p=data.paper_trading||{},book=p.updated_at?.slice(0,10);
    const days=[...new Set((data.assets||[]).map(x=>x.daily_date).filter(Boolean))].sort();
    const market=days.at(-1),ok=proof?.schema===1&&proof.snapshot===data.generated_at&&proof.book_day===book;
    const lag=(!book||!market)?'日期待核':book<market?'账本未更新到行情日':book>market?'行情与账本日期待核':(ok&&proof.missing?.length?'刷新未核齐':'行情与账本日期一致');
    const dates=typeof module!=='undefined'&&module.exports?require('./decision-dates.js'):DecisionDates;
    const groups=[['择优组合',p.positions||[],false],['逐品种进攻盘',p.individual_forced?.accounts||[],true]];
    const alerts=[];
    const plans=groups.map(([name,rows,solo])=>{
      const orders=rows.filter(a=>a.frozen_plan).map(a=>{
        const plan=solo?dates.soloPlan(a,p):{target:a.frozen_plan.target_lots};
        const title=e(a.asset||a.name||a.symbol);
        if(plan.stop)alerts.push(title+'：'+plan.action+' → 空仓 · '+plan.note);
        const desc=plan.target===null?plan.label:lots(plan.target)+'　计划执行 '+e(a.frozen_plan.execution_date);
        const text='<p>'+title+'　'+lots(a.signed_lots)+' → '+desc+(plan.note?' · '+plan.note:'')+
          (a.carry_unmapped?' · 旧仓月份待核':'')+'</p>';
        return {text,changed:Number.isInteger(a.signed_lots)&&Number.isInteger(plan.target)&&a.signed_lots!==plan.target,unknown:plan.target===null};
      });
      const changes=orders.filter(o=>o.changed).length,check=orders.filter(o=>o.unknown).length;
      return '<details><summary>'+e(name)+'：'+orders.length+' 个冻结目标，'+changes+' 个手数有变化'+(check?'，'+check+' 个待核':'')+'</summary>'+
        orders.map(o=>o.text).join('')+'</details>';
    }).join('');
    const warnings=[];
    if(ok&&proof.freeze_complete===false)warnings.push('组合或独立盘的下期目标尚未全部冻结');
    if(ok&&proof.missing?.length)warnings.push(proof.missing.join('；'));
    if(ok&&proof.missing_book_days?.length)warnings.push('缺账交易日：'+proof.missing_book_days.join('、'));
    if(ok)for(const [slot,roots] of Object.entries(proof.opening_missing||{}))warnings.push(slot+'无分月开盘证据：'+roots.join('、'));
    const issue=lag!=='行情与账本日期一致'||warnings.length;
    return '<div class="paper-freshness'+(issue?' delayed':'')+'"><b>'+e(lag)+'</b><p>行情快照 '+e(data.generated_at)+' ｜ 确认日K '+e(days.join(' / ')||null)+' ｜ 正式账本 '+e(p.updated_at)+'</p>'+
      (p.phase==='continuous_main'?'<p><b>主连模拟 · 分月执行未切换</b>｜分月账封存于 '+e(p.month_archive_date)+'。收盘盯市与冻结目标分开；主连换月跳价可能影响收益。</p>':'')+
      (p.mark_day?'<p><b>'+e(p.mark_day)+' 已盯市</b> · 实际入账 '+e(p.mark_recorded_at)+'｜'+e(p.next_session||'下一交易时段')+'：'+(p.freeze_status==='frozen'?'已冻结目标（非成交），封存于 '+e(p.frozen_at):'未冻结新目标，保留原仓；不是目标零手。')+'</p>':'')+
      (issue?'<p>未核实的交易日不按零盈亏展示；冻结目标不是成交。</p>':'')+
      (warnings.length?'<p>'+e(warnings.join('；'))+'</p>':'')+
      (!ok?'<p>本批次云端核验回执待核。</p>':'')+alerts.map(s=>'<p><b>'+s+'</b>（计划，非成交）</p>').join('')+plans+'</div>';
  }
  let last=null,receipt=null,pending=false,attempt=0;
  function render(data){
    const node=document.getElementById('paperFreshness');if(!node)return;
    const key=data.generated_at;
    if(key!==last){last=key;receipt=null;pending=false;attempt=0}
    const paint=()=>{const opened=[...node.querySelectorAll('details')].map(x=>x.open);node.innerHTML=html(data,receipt);node.querySelectorAll('details').forEach((x,i)=>x.open=!!opened[i])};
    paint();
    if(!key||pending||receipt||Date.now()-attempt<60000)return;
    pending=true;attempt=Date.now();
    fetch('refresh-status.json?t='+encodeURIComponent(key),{cache:'no-store'}).then(r=>{if(!r.ok)throw Error();return r.json()}).then(r=>{
      if(last===key&&r.snapshot===key){receipt=r;paint()}
    }).catch(()=>{}).finally(()=>{if(last===key)pending=false});
  }
  return {html,render};
})();
if(typeof module!=='undefined')module.exports=PaperHealth;
