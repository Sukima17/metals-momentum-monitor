/* Shanghai calendar from allocation_clock.HOLIDAYS; parity is checked in CI. */
const DecisionDates=(()=>{
  const holidays={"2026":["01-01","01-02","02-16","02-17","02-18","02-19","02-20","02-23","04-06","05-01","05-04","05-05","06-19","09-25","10-01","10-02","10-05","10-06","10-07"],"2027":["01-01","02-05","02-08","02-09","02-10","02-11","02-12","04-05","05-03","05-04","05-05","06-09","09-15","10-01","10-04","10-05","10-06","10-07"]};
  const fmt=t=>new Date(t).toISOString().slice(0,10), dayMS=86400000;
  function trading(t){
    const day=fmt(t),h=holidays[day.slice(0,4)],w=new Date(t).getUTCDay();
    return h?!!(w&&w<6&&!h.includes(day.slice(5))):null;
  }
  function walk(t,step){for(let i=0;i<35;i++,t+=step*dayMS){const c=trading(t);if(c===null)return null;if(c)return fmt(t);}return null;}
  function expected(now=new Date()){
    const local=new Date(+now+8*3600000).toISOString(),t=Date.parse(local.slice(0,10)+'T00:00:00Z');
    return walk(t-(local.slice(11,16)<'15:05'?dayMS:0),-1);
  }
  function next(day){return day?walk(Date.parse(day+'T00:00:00Z')+dayMS,1):null;}
  function watch(symbol,now=new Date()){
    const local=new Date(+now+8*3600000).toISOString(),hm=local.slice(11,16),t=Date.parse(local.slice(0,10)+'T00:00:00Z');
    if(hm>='09:20'&&hm<='10:15'||hm>='10:50'&&hm<='11:30'||hm>='13:50'&&hm<='15:00')return trading(t)===true;
    if(hm<'21:20'&&hm>'02:30')return false;
    const start=hm<='02:30'?t-dayMS:t;
    let wd=start+dayMS;while([0,6].includes(new Date(wd).getUTCDay()))wd+=dayMS;
    if(!trading(start)||next(fmt(start))!==fmt(wd))return false;
    if(['AU0','AG0'].includes(symbol))return true;
    if(['CU0','AL0','PB0','ZN0','AO0','NI0','SN0','SS0'].includes(symbol))return hm>='21:20'||hm<='01:00';
    return ['RB0','HC0','I0','J0','JM0'].includes(symbol)&&hm>='21:20'&&hm<='23:00';
  }
  function cutoff(day){
    const due=next(day);if(!due)return NaN;
    let t=Date.parse(day+'T00:00:00Z')+dayMS;
    while([0,6].includes(new Date(t).getUTCDay()))t+=dayMS;
    return Date.parse(fmt(t)===due?day+'T21:00:00+08:00':due+'T09:00:00+08:00');
  }
  function researchOK(a,r,day){const c=a?.daily_candles?.at(-1);
    return !!(day&&a.daily_date===day&&c?.date===day&&c.close===a.daily_close&&a.daily_close>0&&r?.date===day&&r.action);}
  // Display only. A previous close never satisfies today's research or order checks.
  function researchState(a,r,day){
    const asOf=a?.daily_date;
    if(!/^\d{4}-\d\d-\d\d$/.test(asOf)||!researchOK(a,r,asOf)||day&&asOf>day)return 'missing';
    return asOf===day?'current':'previous';
  }
  function target(f,b,day){
    if(!f||!b||!day||b.book_day!==day||b.freeze_status!=='frozen'||f.signal_date!==day||f.recorded_at!==b.frozen_at||
       !Number.isInteger(f.target_lots)||f.execution_date!==b.next_session||b.next_session!==next(day))return null;
    const stamp=Date.parse(f.recorded_at);
    return stamp>=Date.parse(day+'T15:05:00+08:00')&&stamp<cutoff(day)?f.target_lots:null;
  }
  return {holidays,expected,next,cutoff,target,researchOK,researchState,watch};
})();
if(typeof module!=='undefined')module.exports=DecisionDates;
