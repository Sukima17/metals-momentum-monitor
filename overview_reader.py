"""Read-only website projection. Its sole output is overview-close.json."""
import argparse, gzip, json, math, statistics
from datetime import date, timedelta
from pathlib import Path
import close_methods as cm
import research_backtest as rb

ROOT = Path(__file__).resolve().parent
KEYS = ('open','high','low','close')
UNKNOWN = (KeyError, ValueError, TypeError, IndexError, ArithmeticError)
def read(p): return json.loads(p.read_bytes())
def need(v, reason):
    if not v: raise ValueError(reason)
def unpack(rows):
    return [dict(datetime=d,**dict(zip(KEYS,v))) for d,*v in rows]
def floor(d): return (date.fromisoformat(d)-timedelta(days=365)).isoformat()+' 00:00:00'

def main_bars(seed, asset, rawdir):
    day=asset['daily_date']; bars=unpack(seed)
    kept={r['datetime']:r for r in bars if r['datetime']<=day}
    tail=asset['daily_candles']
    need(tail and tail[-1]['date']==day,'缺本日确认K线')
    def append(items, field):
        rows={str(r[field])[:10]:{k:r[k] for k in KEYS} for r in items if str(r[field])[:10]<=day}
        need(kept.keys() & rows.keys(),'无可核对的重叠日K')
        for d,r in sorted(rows.items()):
            if d in kept:
                need(all(math.isclose(kept[d][k],r[k],abs_tol=1e-7,rel_tol=0) for k in KEYS),'重叠日K被修订')
            elif d>maxseed:
                need(all(isinstance(r[k],(int,float)) and r[k]>0 for k in KEYS),'缺有效OHLC')
                kept[d]=dict(datetime=d,**r)
    maxseed=bars[-1]['datetime']
    if tail[0]['date']>maxseed:
        append(read(rawdir/(asset['symbol']+'_daily.json'))['bars'],'datetime')
    append(tail,'date')
    return [kept[t] for t in sorted(kept)]

def consensus(bars,tick,d):
    need(len(bars)>=205 and bars[-1]['datetime']==d,'预热或同日收盘不足')
    boll=rb._make_bollinger_cci_signal(); sides=[]
    for i in range(len(bars)):
        b=boll(bars,i) if i>=60 else 0
        if i<200:
            sides.append(0)
            continue
        votes=[rb._fdt_channel_baseline(bars,i),b,rb._ewmac_ensemble(bars,i),rb._tsmom_ensemble(bars,i)]
        need(all(type(x) is int and x in (-1,0,1) for x in votes),'四票不完整')
        sides.append(int(votes.count(1)>=3)-int(votes.count(-1)>=3))
    fit=rb.run_strategy(bars,lambda bs,i:sides[i],tick,'daily',.00012,1,200,floor(d))
    n,ret,sh=fit['trades'],fit['net_return_pct'],fit['sharpe']
    return dict(date=d,votes=votes,fit=dict(n=n,ret=ret,sh=sh,passed=n>=8 and ret>0 and sh>0))

def selected_side(c,bs,tick,d):
    if not c:return None
    methods={'daily_four_factor':(cm._daily_four_factor,60),'fibonacci_0618':(cm._fibonacci_channel,60),'ma_trend':(cm._ma_trend,60),'turtle_20_10':(cm._make_turtle_signal(),60),'bollinger_cci':(cm._make_bollinger_cci_signal(),60),'tsmom_ensemble':(cm._tsmom_ensemble,130),'ewmac_ensemble':(cm._ewmac_ensemble,200),'fdt_channel':(cm._fdt_channel_baseline,60)}
    args=tick,'daily',.00012,1
    if c['key']=='four_factor_fib_atr': v=cm.run_four_factor_fib_atr(bs,*args,60,floor(d))
    else:
        fn,w=methods[c['key']];v=cm.run_strategy(bs,fn,*args,w,floor(d))
    need(v.get('signal_asof','')[:10]==d and v['next_method_target'] in (-1,0,1),'无当前收盘方向')
    return v['next_method_target']

def factors(bs):
    cl=[b['close'] for b in bs];p=cl[-1];w=bs[-21:-1];ret=p/cl[-6]-1;ma=statistics.mean(cl[-20:]);rsi=cm._rsi(cl,len(cl)-1)
    l=sum((ret>.03,p>max(b['high'] for b in w),p>ma,50<=rsi<=70));s=sum((ret<-.03,p<min(b['low'] for b in w),p<ma,30<=rsi<=50))
    return int(l>=3)-int(s>=3),l,s

def describe(a,bs):
    d=a['daily_date']; candidates=a['strategy_selection']['candidates']
    need(any(str(r.get('sample_end',''))[:10]==d for r in candidates),'缺同日方法排名')
    c=next((r for r in candidates if r['passed'] and str(r['sample_end'])[:10]==d and r['key']!='risk_adjusted_trend'),None)
    m=selected_side(c,bs,a['tick'],d);ff,l,s=factors(bs);prev=factors(bs[:-1])[0]
    need((l,s)==(a['long_count'],a['short_count']),'四因子与确认日K不符')
    q=a['trend_quality'].get('risk_adjusted_trend');v=a['volatility_control'];mult=v.get('position_multiplier') if v.get('regime')!='unknown' else None
    quality='不适用' if not m else '待核' if q is None else '不足' if abs(q)<=.25 else '支持' if m*q>0 else '背离'
    vol='待核' if mult is None else '暂停新增' if mult<=0 else '正常' if mult>=1 else '缩至 '+str(round(mult*100))+'%'
    action='观望';reason='没有通过门槛的适配方法' if c is None else '合格方法当前给出空仓信号'
    if m:
        action='观察偏多' if m>0 else '观察偏空'
        if not mult or mult<0:reason='仓位暂停新增或数据待核'
        elif quality!='支持':reason='风险趋势'+quality
        elif ff!=m:reason='四因子未触发' if not ff else '四因子与方法方向相反'
        else:action='顺势做多' if m>0 else '顺势做空';reason='收盘方法与技术触发同向，风险趋势支持'
    return dict(action=action,reason=reason,side=m,key=(c or {}).get('key'),method=(c or {}).get('name'),q=q,quality=quality,vol=vol,lc=l,sc=s,factor='未触发' if not ff else ('新触发' if prev!=ff else '延续')+('做多' if ff>0 else '做空'))

def month_bars(seed,base,day,main,report,evidence):
    raw=unpack(seed['bars']);scale=seed['scale'];root=seed['root'];sym=seed['symbol']
    if day==base:return raw,scale
    need(day>base and report.get('asof','')>=day,'当日分月链尚未核齐')
    events=[e for e in report['routes'] if e['root']==root and e['date']<=day]
    before=[e for e in events if e['date']<=base]
    need(before and before[-1]['new']==sym,'分月起点映射待核')
    changes={e['date']:e for e in events if e['date']>base}
    for bar in main:
        d=bar['datetime']
        if d<=base:continue
        p=evidence/'chains'/d/(root+'.json');need(p.is_file(),'缺确认分月行情 '+d)
        doc=read(p);need(doc.get('complete') and doc['root']==root and doc['date']==d,'分月链不完整')
        months=doc['contracts'];roll=changes.get(d)
        if roll:
            need(roll['old']==sym and roll['prior_open']==months[sym]['open'] and roll['new_open']==months[roll['new']]['open'],'缺换月两腿')
            scale*=roll['prior_open']/roll['new_open'];sym=roll['new']
        leg=months[sym];need(all(isinstance(leg[k],(int,float)) and leg[k]>0 for k in (*KEYS,'volume')),'分月OHLC待核')
        raw.append(dict(datetime=d,**{k:leg[k]*scale for k in KEYS}))
    return raw,scale

def build(site,evidence,report,rawdir,checkpoints=None):
    market=read(site/'latest.json')
    seed=json.loads(gzip.decompress((ROOT/'state/overview-history-v1.json.gz').read_bytes()))
    monthly=read(report) if report.is_file() else {}
    from overview_tickets import verified_tickets,replay_tickets
    replay=replay_tickets(market,read(ROOT/'config.json'))
    official={}
    try:
        official=verified_tickets(site,market,monthly,evidence,checkpoints or evidence.parent/'official/checkpoints')
    except (*UNKNOWN,OSError) as err:
        print('Official direction unavailable (no fallback to main-contract or holdings):',err)
    legacy=site/'paper-history-legacy.json'
    old={p['asset_id']:p.get('executed_plan') for p in read(legacy).get('positions',[])} if legacy.is_file() else {}
    rows={}
    for a in market['assets']:
        i=a['id'];d=a.get('daily_date');r=rows[i]=dict(date=d)
        if i in official and official[i]['date']==d:r['official']=official[i]
        elif i in replay and replay[i]['date']==d:r['rule_replay']=replay[i]
        if old.get(i):
            f=old[i]
            r['legacy_plan']={'signal_date':f.get('signal_date'),'reason':f.get('reason'),'sizing_basis':{'method':(f.get('sizing_basis') or {}).get('method')}}
        try:
            need(d and a.get('status')!='missing','缺确认日数据')
            bs=main_bars(seed['main'][i],a,rawdir)
        except (*UNKNOWN,OSError) as err:r['error']=str(err);continue
        try:r.update(describe(a,bs))
        except (*UNKNOWN,OSError) as err:r['error']=str(err)
        try:r['main']=consensus(bs,a['tick'],d)
        except (*UNKNOWN,OSError) as err:r['main_error']=str(err)
        try:
            need(i in seed['month'],'候选池外，无分月核验数据')
            bars,scale=month_bars(seed['month'][i],seed['day'],d,bs,monthly,evidence)
            r['month']=consensus(bars,a['tick']*scale,d)
        except (*UNKNOWN,OSError) as err:r['month_error']=str(err)
    (site/'overview-close.json').write_text(json.dumps(dict(snapshot=market['generated_at'],rows=rows),ensure_ascii=False,separators=(',',':'),allow_nan=False),encoding='utf8')
    print('Research only:',len(rows),'assets;',sum('main' in r for r in rows.values()),'main;',sum('month' in r for r in rows.values()),'month')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--site',type=Path,default=ROOT/'dist');p.add_argument('--raw',type=Path,default=ROOT/'state/raw');p.add_argument('--report',type=Path,default=ROOT/'.month-report/report.json');p.add_argument('--evidence',type=Path,default=ROOT/'.month-report/evidence')
    opt=p.parse_args();build(opt.site,opt.evidence,opt.report,opt.raw)
