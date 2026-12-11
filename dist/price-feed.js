/* Browser-only quotes. Never change confirmed candles, model timestamps, votes or accounts. */
const PriceFeed=(()=>{
  const endpoint='https://raw.githubusercontent.com/Sukima17/metals-momentum-monitor/codex/intraday-prices/quotes.json';
  const ms=s=>Date.parse(String(s||'').replace(' ','T')+'+08:00');
  function merge(data,feed){
    const at=Date.parse(feed?.observed_at),base=Date.parse(data.generated_at);
    if(feed?.schema!==1||!Number.isFinite(at)||!Number.isFinite(base)||at<=base||at>Date.now()+90000)return data;
    if(feed.breadth?.valid>0&&feed.breadth.generated_at===feed.observed_at)data.market_breadth=feed.breadth;
    for(const a of data.assets||[]){
      const q=feed.rows?.[a.symbol],bt=ms(q?.bar_time);
      if(!(q?.price>0)||!Number.isFinite(bt)||bt>at||bt<(ms(a.bar_time)||0))continue;
      a.price=q.price;a.bar_time=q.bar_time;
      if(a.daily_close>0)a.change_pct=100*(q.price/a.daily_close-1);
      const l=q.live_daily;
      if(l?.provisional&&l.confirmed_date===a.daily_date&&l.date>a.daily_date&&feed.base_snapshot===data.generated_at){
        a.live_daily=l;
        if(a.timeframes)a.timeframes.day_live={signal:l.signal,vote:l.long_count-l.short_count,confirmed:false};
      }
    }
    data.price_updated_at=feed.observed_at;return data;
  }
  async function read(data){
    if(!['sukima17.github.io','127.0.0.1','localhost'].includes(location.hostname))return data;
    if(location.hostname!=='sukima17.github.io')return data; // local research fixtures stay isolated
    try{const r=await fetch(endpoint+'?slot='+Math.floor(Date.now()/60000),{signal:AbortSignal.timeout(4000)});
      if(r.ok)return merge(data,await r.json())}catch{}return data;
  }
  return {merge,read};
})();
if(typeof module!=='undefined')module.exports=PriceFeed;
