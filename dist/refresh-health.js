/* Public observations, not browser time, are the evidence for each badge. */
const RefreshHealth=(()=>{
  const day=s=>String(s||'').slice(0,10), dateRE=/^\d{4}-\d\d-\d\d$/;
  function coverage(rows,value){
    const dates=rows.map(value).filter(s=>dateRE.test(day(s))).map(day).sort(),latest=dates.at(-1);
    return latest?latest+' · '+dates.filter(d=>d===latest).length+'/'+rows.length:'待核 · 0/'+rows.length;
  }
  function items(d,now=Date.now()){
    const assets=d.assets||[],p=d.paper_trading||{},solo=p.individual_forced?.accounts||[];
    const bars=assets.filter(a=>a.price>0&&dateRE.test(day(a.bar_time))).map(a=>a.bar_time).sort(),last=bars.at(-1);
    const time=s=>Date.parse(String(s).replace(' ','T')+'+08:00');
    const fresh=bars.filter(s=>time(s)<=now&&now-time(s)<=20*60000).length;
    const target=p.freeze_status==='frozen'&&p.frozen_at&&p.next_session?
      day(p.frozen_at)+' → '+p.next_session+'（非成交）':'未核实当期冻结';
    return [['最近报价',last?last.slice(0,16)+' · '+fresh+'/'+assets.length+' 在最近20分钟内'+(fresh<assets.length?'（其余休市或延迟）':''):'待核'],
      ['确认日 K',coverage(assets,a=>a.daily_date)],['原盘盯市',p.book_day||'待核'],
      ['逐品种盯市',coverage(solo,a=>a.confirmed_date)],['原盘目标',target],
      ['最近确认总持仓',coverage(assets,a=>a.last_confirmed_oi_day||(['weighted_contract','aggregate_all_contracts'].includes(a.position_changes?.mode)?a.position_changes.as_of:null))]];
  }
  function render(d){
    const el=document.getElementById('refreshHealth');if(!el)return;
    el.replaceChildren(...items(d).map(([label,value])=>{const span=document.createElement('span'),b=document.createElement('strong');
      b.textContent=label+' ';span.append(b,document.createTextNode(value));return span;}));
    const extra=document.createElement('span');el.append(extra);
    window.SelectiveForward?.read().then(x=>{
      if(!extra.isConnected)return;
      extra.textContent='两新盘 '+(x.book_day!==d.paper_trading?.book_day?'批次待核':!x.common_start?'待首次共同收盘':
        (x.comparison_day||'待核')+' · '+['overview_method_v1','overview_four_v1'].map((k,i)=>(i?'四法':'适配')+
        (x.accounts?.[k]?.plans?.length===13?'已列 13 项计划':'计划未齐')).join(' / '));
    }).catch(()=>{extra.textContent='两新盘回执待核';});
    const audit=document.createElement('span');el.append(audit);
    fetch('refresh-status.json?t='+Date.now(),{cache:'no-store'}).then(r=>{if(!r.ok)throw Error();return r.json()}).then(r=>{
      if(!audit.isConnected)return;
      const want=DecisionDates.expected();
      if(r.expected!==want){audit.textContent='应核 '+(want||'日历待核')+'：最近回执 '+r.expected+'，不作为最新确认';return;}
      if(r.snapshot!==d.generated_at){audit.textContent='收盘回执与快照批次不同，待核';return;}
      const k=r.research?.modules?.['确认日K与品种研究'];
      const c=r.account_receipt;
      if(c?.day===want){
        const parts=Object.entries({original:'原盘',overview_method_v1:'适配',overview_four_v1:'四法',solo:'逐品种'})
          .filter(([id])=>c.groups[id]).map(([id,label])=>label+' '+c.groups[id].frozen+'/'+c.groups[id].targets);
        audit.textContent='应核 '+want+' · 确认日 K '+(k?k.ready+'/'+k.total:'待核')+
          ' · 盯市 '+c.marked+'/'+c.accounts+' · '+c.next_session+' 冻结 '+c.frozen+'/'+c.targets+'（计划非成交） · '+parts.join(' · ')+
          (r.freeze_complete?'':Date.now()>=DecisionDates.cutoff(want)?' · 截止后不补单':' · 等待核齐');
        return;
      }
      audit.textContent='应核 '+r.expected+'：确认日 K '+(k?k.ready+'/'+k.total:'待核')+' · '+
        (r.book_day===r.expected?'原盘盯市已到':'原盘盯市未到')+' · '+(r.freeze_complete===true?'原盘及逐品种冻结齐全':Date.now()>=DecisionDates.cutoff(want)?'冻结窗口已过，未核实目标不补单':'当期冻结待核');
    }).catch(()=>{audit.textContent='无法读取收盘回执';});
  }
  function scanLine(d,el){
    const time=new Date(d.generated_at);
    el.textContent='模型扫描 '+time.toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false})+'（北京时间）';
    el.classList.toggle('stale',Date.now()-time.getTime()>36*3600000);
  }
  return {items,render,scanLine};
})();
if(typeof module!=='undefined')module.exports=RefreshHealth;
