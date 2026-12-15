/* Browser-only quotes. Never change confirmed candles, model timestamps, votes or accounts. */
const PriceFeed=(()=>{
  const endpoint='https://raw.githubusercontent.com/Sukima17/metals-momentum-monitor/codex/intraday-prices/quotes.json';
  const ms=s=>Date.parse(String(s||'').replace(' ','T')+'+08:00');
  function merge(data,feed){
    const at=Date.parse(feed?.observed_at),base=Date.parse(data.generated_at);
    if(feed?.schema!==1||!Number.isFinite(at)||!Number.isFinite(base)||at>Date.now()+90000)return data;
    if(at>Math.max(base,Date.parse(data.market_breadth?.generated_at)||0)&&feed.breadth?.valid>0&&feed.breadth.generated_at===feed.observed_at)data.market_breadth=feed.breadth;
    if(at>(Date.parse(data.quote_checked_at)||0))data.quote_checked_at=feed.observed_at;
    let newest=0;
    for(const a of data.assets||[]){
      const q=feed.rows?.[a.symbol],bt=ms(q?.bar_time);
      if(!(q?.price>0)||!Number.isFinite(bt)||bt>at||bt<(ms(a.bar_time)||0)||(at<=base&&bt==ms(a.bar_time)))continue;
      a.price=q.price;a.bar_time=q.bar_time;
      newest=Math.max(newest,bt);
      if(a.daily_close>0)a.change_pct=100*(q.price/a.daily_close-1);
      const l=q.live_daily;
      if(l?.provisional&&l.confirmed_date===a.daily_date&&l.date>a.daily_date&&feed.base_snapshot===data.generated_at){
        a.live_daily=l;
        if(a.timeframes)a.timeframes.day_live={signal:l.signal,vote:l.long_count-l.short_count,confirmed:false};
      }
    }
    if(newest)data.price_updated_at=new Date(Math.max(newest,Date.parse(data.price_updated_at)||0)+8*3600000).toISOString().slice(0,19)+'+08:00';
    return data;
  }
  let fallbackAt=0,canonical=null;
  async function read(data){
    if(!['sukima17.github.io','127.0.0.1','localhost'].includes(location.hostname))return data;
    if(location.hostname!=='sukima17.github.io')return data; // local research fixtures stay isolated
    try{const r=await fetch(endpoint+'?slot='+Math.floor(Date.now()/60000),{signal:AbortSignal.timeout(4000)});
      if(r.ok)merge(data,await r.json())}catch{}
    if(canonical)merge(data,canonical);
    const now=Date.now(),local=new Date(now+8*3600000).toISOString(),day=local.slice(0,10),afterClose=local.slice(11,16)>='15:04'&&local.slice(11,16)<'16:05';
    const stale=a=>DecisionDates.watch(a.symbol)&&(afterClose?ms(a.bar_time)!==ms(day+' 15:00:00'):now-(ms(a.bar_time)||0)>20*60000);
    if((data.assets||[]).some(stale)&&now-fallbackAt>300000){
      fallbackAt=Date.now();
      try{
        const r=await fetch('https://api.github.com/repos/Sukima17/metals-momentum-monitor/contents/quotes.json?ref=codex/intraday-prices&slot='+Math.floor(Date.now()/300000),
          {headers:{Accept:'application/vnd.github.raw+json'},cache:'no-store',signal:AbortSignal.timeout(4500)});
        if(r.ok){const f=await r.json();if(f.schema===1){canonical=f;merge(data,f);}}
      }catch{}
    }
    return data;
  }
  return {merge,read};
})();
if(typeof module!=='undefined')module.exports=PriceFeed;
