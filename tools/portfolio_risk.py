"""Read-only projection of the already verified public close, never a source of orders."""
import math

KEYS=('original','overview_method_v1','overview_four_v1')


def require(ok,message):
    if not ok:
        raise ValueError(message)


def positive(v):
    return type(v) in (float,int) and math.isfinite(v) and v>0


def exposure(symbol,lots,mult,price,margin):
    require(type(lots) is int and lots and all(positive(v) for v in (mult,price,margin)),
            f'{symbol} 持仓、乘数、价格或保证金不完整')
    return dict(s=symbol,n=lots,m=mult,p=price,g=margin)


def account(key,history,manifest):
    day=history['book_day']
    row=manifest['accounts'][key]
    equity=row['current_equity']
    book=history if key=='original' else history.get('selective_challengers',{}).get(key)
    require(positive(equity),'账户权益待核')
    pos=[]
    if book:
        end=book['daily_history'][-1]
        require(book['book_day']==day==end['date'] and end['equity']==equity,'三盘盯市批次不同')
        asof=day
        for z in book['positions']:
            if z['signed_lots']:
                p=exposure(z['symbol'],z['signed_lots'],z['contract_multiplier'],z['current_price'],z['margin_occupied_cny'])
                require(math.isclose(abs(p['n'])*p['p']*p['m'],z['notional_cny'],abs_tol=.01),'持仓名义金额待核')
                pos.append(p)
    else:
        reg=manifest.get('registration') or {}
        require(manifest['status']=='awaiting_common_close' and reg.get('signal_day')==day and not manifest.get('common_start'),
                '新盘没有同批收盘或已登记起始仓')
        asof=reg['trading_day']
        for z in reg['balances'][key]['change_history']:
            require(z['initial_balance'] and z['execution_date']==asof,'起始仓日期不符')
            pos.append(exposure(z['symbol'],z['to_lots'],z['multiplier'],z['price'],
                                abs(z['to_lots'])*z['multiplier']*z['price']*z['margin_rate']))
    require(len({z['s'] for z in pos})==len(pos) and
            {z['s']:z['n'] for z in pos}=={z['symbol']:z['lots'] for z in row['positions']},
            '账户与三盘持仓回执不符')
    metrics=row.get('metrics') or {}
    if manifest.get('common_start'):
        require(positive(metrics.get('peak_equity')) and metrics['peak_equity']>=equity
                and metrics['ending_equity']==equity and manifest['comparison_day']==day,'同期权益峰值待核')
    return dict(eq=equity,asof=asof,init=not bool(book),pos=pos,peak=metrics.get('peak_equity'),
                breach=metrics.get('first_breach'))


def packet(m,h,v,receipt):
    """Do not let incomplete optional risk observations block a verified book close."""
    try:
        day=h['book_day']
        require(receipt['snapshot']==m['generated_at'] and day==receipt['book_day']==v['book_day']==m['paper_trading']['book_day'],
                '行情和账户回执不同批')
        books=[account(k,h,v) for k in KEYS]
        assets={a['symbol']:a for a in m['assets']}
        series={}
        for b in books:
            for p in b['pos']:
                s=p['s']
                a=assets[s]
                require(a['multiplier']==p['m'],s+' 乘数不符')
                if s not in series:
                    bars=[[r['date'],r['close']] for r in a['daily_candles'] if r['date']<=day][-61:]
                    require(len(bars)==61 and bars[-1][0]==day and all(positive(x) for _,x in bars)
                            and [d for d,_ in bars]==sorted({d for d,_ in bars}),s+' 有效日线不足或日期重复')
                    series[s]=dict(name=a['name'],bars=bars)
                require(b['init'] or p['p']==series[s]['bars'][-1][1],s+' 账本参考价与日线不符')
        require(len({tuple(d for d,_ in a['bars']) for a in series.values()})<=1,'持仓品种的交易日不一致')
        return dict(day=day,stamp=m['generated_at'],run=receipt['run'],common=v.get('common_start'),books=books,series=series)
    except (KeyError,ValueError,TypeError,IndexError) as e:
        return dict(error=str(e) if isinstance(e,ValueError) else '缺少可核验的账户或行情字段')
