"""Build the selective book's inputs at confirmed close, independently of mutable display fields."""
from datetime import datetime,timedelta
from allocation_clock import exact_bar


def close_direction(daily_signal, confirmation):
    if daily_signal == "long" and confirmation >= 0:
        return "long"
    if daily_signal == "short" and confirmation <= 0:
        return "short"
    if daily_signal == "watch_long" or confirmation >= 3:
        return "watch_long"
    if daily_signal == "watch_short" or confirmation <= -3:
        return "watch_short"
    return "neutral"


def build(asset,daily,hourly,config):
    import momentum_monitor as m
    import close_methods as rb
    day=daily[-1]['datetime'][:10];bar=exact_bar(asset,day)
    if not bar or asset.get('daily_date','')[:10]!=day:return None
    cutoff=day+' 15:00:00'
    hh=[b for b in hourly if b['datetime'].replace('T',' ')<=cutoff]
    if len(hh)<25 or hh[-1]['datetime'].replace('T',' ')!=cutoff:return None
    week=m.aggregate_weekly(daily)
    if len(week)<25:return None
    votes=m.timeframe_trend(hh,'小时')['vote']+m.timeframe_trend(week,'周')['vote']
    df=m.daily_four_factor(daily,len(daily)-1,config)
    if not df:return None
    d=df['signal']
    side=close_direction(d,votes)
    trend=m.trend_quality_snapshot(daily);vol=m.volatility_position_control(daily,int(config['atr_period']))
    if trend['status']!='ok' or vol['regime']=='unknown':return None
    selection=asset['strategy_selection'];sel=selection.get('selected');method=[]
    if sel:
        if str(sel.get('sample_end',''))[:10]!=day:return None
        key=sel['key'];args=(asset['tick'],'daily',config.get('commission_per_side_bps',1.2)/10000,config.get('slippage_ticks_per_side',1))
        start=(datetime.fromisoformat(day)-timedelta(days=config.get('backtest_calendar_days',365))).isoformat(sep=' ')
        if key=='four_factor_fib_atr':z=rb.run_four_factor_fib_atr(daily,*args,60,start)
        else:
            methods={'daily_four_factor':(rb._daily_four_factor,60),'ma_trend':(rb._ma_trend,60),'fibonacci_0618':(rb._fibonacci_channel,60),'fdt_channel':(rb._fdt_channel_baseline,60),'turtle_20_10':(rb._make_turtle_signal(),60),'bollinger_cci':(rb._make_bollinger_cci_signal(),60),'ewmac_ensemble':(rb._ewmac_ensemble,200),'tsmom_ensemble':(rb._tsmom_ensemble,130),'risk_adjusted_trend':(rb._risk_adjusted_trend_signal,60)}
            if key not in methods:return None
            fn,w=methods[key];z=rb.run_strategy(daily,fn,*args,w,start)
        if str(z.get('signal_asof',''))[:10]!=day:return None
        method=[{'key':key,'latest_target':z['next_method_target'],'signal_asof':day}]
    levels=asset.get('risk_levels') or {}
    if levels.get('entry_reference')!=bar['close'] or levels.get('source_date')!=day:return None
    return dict(symbol=asset['symbol'],asof=day,hour_asof=cutoff,price=bar['close'],signal=side,
                factor_dates=dict(technical=df.get('date',day)[:10], method=day, trend=day, volatility=day, stops=levels['source_date']),
                trend_quality=trend,volatility_control=vol,risk_levels=dict(levels),
                strategy_selection={'selected':dict(sel) if sel else None},strategy_comparison=method,
                calendar_spread={}) # non-voting live spread is not close evidence
def for_freeze(asset,day):
    return checked_packet(asset,day,asset.get('allocation_close_inputs') or {})

def checked_packet(asset,day,pkt):
    b=exact_bar(asset,day)
    if (not b or pkt.get('symbol')!=asset['symbol'] or pkt.get('asof')!=day
        or asset.get('daily_date','')[:10]!=day or pkt.get('hour_asof')!=day+' 15:00:00'
        or pkt.get('price')!=b['close'] or pkt.get('risk_levels',{}).get('source_date')!=day):return None
    stamps=pkt.get('factor_dates') or {}
    if any(stamps.get(key)!=day for key in ('technical','method','trend','volatility','stops')):return None
    sel=pkt.get('strategy_selection',{}).get('selected')
    if sel and (str(sel.get('sample_end',''))[:10]!=day or not any(
        r.get('key')==sel.get('key') and r.get('signal_asof')==day and r.get('latest_target') in (-1,0,1)
        for r in pkt.get('strategy_comparison',[]))):return None
    return {**asset,**pkt}
