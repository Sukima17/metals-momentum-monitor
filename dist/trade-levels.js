/* Shared read-only display model. No order or ledger writes. */
const TradeLevels=(()=>{
  const pos=n=>Number.isFinite(n)&&n>0;
  const snap=(p,t,side)=>{if(!pos(p)||!pos(t))return null;
    return Number(((side>0?Math.ceil(p/t-1e-8):Math.floor(p/t+1e-8))*t).toFixed(8))};
  function plan(a,data){
    const book=data.paper_trading, position=book?.positions?.find(r=>r.asset_id===a.id);
    const scope=book?.scope, member=scope?.some(r=>r.id===a.id);
    const lots=position?.signed_lots, next=position?.frozen_plan?position.next_target_lots:null;
    const closed={primary:null,secondary:null};
    if(!Array.isArray(scope)||!Array.isArray(book?.positions))return {...closed,status:"unknown",label:"组合账本待核"};
    if(!member)return {...closed,status:"outside",label:"不在择优候选池"};
    if(!Number.isInteger(lots))return {...closed,status:"unknown",label:"组合持仓待核"};
    if(position?.carry_unmapped&&lots)return {...closed,status:"held",label:"承接"+(lots>0?"多":"空")+" "+Math.abs(lots)+"手 · 月份待核",note:"沿用旧仓敞口；旧价位不是分月开仓、止损或目标价。"};
    if(lots===0)return {...closed,status:"flat",label:"组合空仓",note:Number.isInteger(next)&&next!==0?"已冻结下期"+(next>0?"建多":"建空")+"计划，尚未成交。":""};
    const side=Math.sign(lots),lv=a.risk_levels||{};
    const atr=book.phase==="delivery_month"?(pos(position.contract_atr)?position.contract_atr:null):
      pos(lv.entry_reference)&&pos(lv.long_atr_stop)?(lv.entry_reference-lv.long_atr_stop)/2:null;
    const entry=Object.hasOwn(position,"book_entry_price")?position.book_entry_price:(position.entry_time?position.entry_price:null);
    const targets=[1,2].map(k=>pos(entry)&&pos(atr)?snap(entry+side*k*atr,a.tick,side):null);
    const stop=snap(position.stop_price,a.tick,-side);
    const exit=position.stop_exit_scheduled?"收盘止损已确认，下期开盘退出；平仓价待成交。":
      next===0?"下期冻结目标为空仓，平仓价待成交。":Number.isInteger(next)&&next*lots<0?"下期计划反向，现持仓价位沿用至成交。":position.stop_status;
    return {status:"held",label:"组合持"+(side>0?"多":"空")+" · "+Math.abs(lots)+"手",primary:{kind:"择优组合实持",side,entry,stop,ref:entry,targets,note:exit||"收盘确认止损"},secondary:null};
  }
  function reference(a,data){
    const m=data.market_breadth;
    return m?.metal_details?.find(r=>r.symbol===a.symbol)||
      Object.values(m?.categories||{}).flatMap(c=>c.members||[]).find(r=>r.symbol===a.symbol);
  }
  function quote(a,data,now=Date.now()){
    const r=reference(a,data);
    const raw=String(r?.quote_time||"");
    const m=raw.match(/^(\d{4}-\d\d-\d\d) (\d\d):?(\d\d):?(\d\d)$/);
    function stamp(s){return Date.parse(s.replace(" ","T")+"+08:00")}
    const bar=String(a.bar_time||"").replace("T"," ").slice(0,19),bt=stamp(bar),scan=Date.parse(data.price_updated_at||data.generated_at);
    const candidates=[];
    if(pos(a.price)&&Number.isFinite(bt)&&bt<=scan+1000)candidates.push({value:a.price,at:bar,ts:bt,label:"最近5分钟收盘"});
    if(m&&pos(r.price)){
      const s=m[1]+" "+m.slice(2).join(":"),ts=stamp(s);
      if(Number.isFinite(ts)&&ts<=scan+90000)candidates.push({value:r.price,at:s,ts,label:"最近盘中报价"});
    }
    candidates.sort((a,b)=>b.ts-a.ts||(b.label==="最近盘中报价"?1:-1));
    const best=candidates.find(x=>x.ts<=now+90000);
    if(best){if(now-best.ts>20*60000)best.label+=" · 休市或延迟";return best}
    return pos(a.daily_close)?{value:a.daily_close,at:a.daily_date,label:"仅有确认收盘"}:{value:null,at:"—",label:"行情缺失"};
  }
  function bars(a){
    const good=b=>b&&/^\d{4}-\d\d-\d\d$/.test(b.date)&&[b.open,b.high,b.low,b.close].every(pos)&&b.low<=Math.min(b.open,b.close)&&b.high>=Math.max(b.open,b.close);
    const out=new Map((a.daily_candles||[]).filter(good).map(b=>[b.date,{...b,tag:"已确认"}]));
    const live=a.live_daily||{},date=String(live.date||"").slice(0,10);
    if(live.provisional&&good({...live,date})&&date>String(a.daily_date||"").slice(0,10))out.set(date,{...live,date,tag:live.status==="close_observed"?"收盘待确认":"形成中"});
    return [...out.values()].sort((a,b)=>a.date.localeCompare(b.date));
  }
  function openingNote(a,data){
    const live=a.live_daily;
    if(!live?.provisional||live.source_mode!=='derived_from_real_5m'||!pos(live.open)||live.date<=a.daily_date)return '';
    const q=reference(a,data);
    const label='5 分钟首根开 '+live.open+'（暂估，非成交依据）';
    // Only compare unambiguous day-session quotes; night quotes can carry a calendar date.
    const parts=String(q?.quote_time||'').split(' '),hm=parts[1]?.replaceAll(':','').slice(0,4);
    if(!pos(q?.session_open)||parts[0]!==live.date||!(hm>='0900'&&hm<='1530'))return label+' · 日开待核';
    return label+' · 行情源开 '+q.session_open+(q.session_open===live.open?' · 两源相符，待日线':' · 不一致，待正式日线');
  }
  function spreadCheck(s){
    if(s?.status!=='ok')return '月差待核';
    const gap=s.quote_gap_seconds,lo=s.short_near_long_far,hi=s.long_near_short_far;
    const warnings=[];
    if(!Number.isFinite(gap)||gap<0)warnings.push('时差待核');
    else if(gap>60)warnings.push('两腿相差 '+gap+' 秒');
    if(!Number.isFinite(lo)||!Number.isFinite(hi)||lo>hi)warnings.push('盘口待核');
    else if(lo<=0&&hi>=0)warnings.push('买卖区间跨零或触零');
    return warnings.length?'低可信 · '+warnings.join(' · '):'盘口同向';
  }
  return {plan,quote,bars,openingNote,spreadCheck};
})();
if(typeof module!=="undefined")module.exports=TradeLevels;
