"""Same-session data only. Not imported from sizing, execution or the ledger."""
from datetime import date
from math import isfinite
from statistics import mean

OHLC = ('open','high','low','close')
FIELDS = {'vwap':'日成交均价','week':'周成交均价','avwap':'突破后成交均价','adj':'换月衔接核对'}


def positive(x):
    return isinstance(x,(int,float)) and isfinite(x) and x>0


def fill_turnover(row,bar,multiplier,source):
    """Do not change prices, roll bridges or any previously verified amount."""
    if (not bar or len(bar)!=6 or row[6] is not None or bar[:4]!=row[1:5]
            or not positive(multiplier) or not all(map(positive,bar))
            or bar[4]!=row[5] or not bar[2]<=bar[5]/bar[4]/multiplier<=bar[1]):
        return False
    row[6],row[10]=bar[5],bar[4]
    row[11:12]=[source]
    return True


def restore_turnover(day,assets,tape,root):
    import json
    path=root/'data'/'review-turnover'/(day+'.json')
    if not path.exists():return
    saved=json.loads(path.read_bytes())
    if saved['day']!=day:return
    for a in assets:
        row=tape.get(a['symbol'],{}).get(day)
        rec=saved['observations'].get(row[0]) if row else None
        if not rec or a.get('daily_date')!=day:continue
        bar=rec['bar']
        if rec['source']=='shfe' and a['exchange']=='SHFE' and bar==[*row[1:5],row[10],row[6]]:
            row[11:12]=['shfe']
        elif rec['source']=='east' and a['exchange']=='DCE':
            fill_turnover(row,bar,a['multiplier'],'east')


def calculate(day,a,tape):
    bars = a.get('daily_candles') or []
    why = {}
    out = dict.fromkeys(FIELDS)
    out.update(why=why, roll=[], affected=[], close=a.get('daily_close'))
    def fail(reason):
        why.update(dict.fromkeys(FIELDS,reason))
        return out
    days = [b['date'] for b in bars]
    if (len(days)<21 or days!=sorted(set(days)) or days[-1]!=day or a.get('daily_date')!=day
            or bars[-1]['close']!=out['close'] or not positive(a.get('multiplier'))):
        return fail('确认日、收盘价或历史未核齐')
    def match(i):
        r = tape.get(days[i])
        if r and r[1:5]==[bars[i][k] for k in OHLC] and all(map(positive,r[1:6])):
            return r
    last = match(-1)
    if not last:
        return fail('当日主连与分月量价未匹配')
    end = len(days)-1
    out['active'] = last[0]
    if (last[11:12]==['shfe'] and a.get('exchange')=='SHFE' and last[0][:-4]==a['symbol'][:-1]
            and positive(last[10]) and last[10]!=last[5] and positive(last[6])):
        ref=last[6]/last[10]/a['multiplier']
        if last[3]<=ref<=last[2]:
            out.update(contract_vwap=ref,contract_volume=last[10],main_volume=last[5])
    def avg(key,start):
        amount = volume = 0
        for i in range(start,end+1):
            r = match(i)
            if not r or r[0]!=last[0]:
                why[key] = days[i]+' 跨月或同合约未核实'
                return
            if i==end and positive(r[10]) and r[10]!=r[5]:
                why[key] = f'{days[i]} 成交量不一致：分月日表 {r[10]:g} / 主连 {r[5]:g}'
                return
            if not positive(r[6]) or not positive(r[10]) or not r[3]<=r[6]/r[10]/a['multiplier']<=r[2]:
                why[key] = days[i]+' 缺成交额或量价未通过校验'
                return
            amount += r[6]
            volume += r[10]
            if i!=end and r[10]!=r[5]:
                out.setdefault('contract_volume_days',{})[days[i]]=r[10]
        out[key]=amount/volume/a['multiplier']
    avg('vwap',end)
    week = date.fromisoformat(day).isocalendar()[:2]
    avg('week',next(i for i,d in enumerate(days) if date.fromisoformat(d).isocalendar()[:2]==week))
    anchor=next((j for j in range(end,max(19,end-20),-1)
                 if bars[j]['close']>max(x['high'] for x in bars[j-20:j])
                 or bars[j]['close']<min(x['low'] for x in bars[j-20:j])),None)
    if anchor is None:
        why['avwap']='近 20 日无确认突破' if len(days)>=40 else '历史不足以确认锚点'
    elif anchor==end:
        why['avwap']='当日突破，下个交易日起计'
    elif not match(anchor) or match(anchor)[0]!=last[0]:
        why['avwap']='突破日跨月或月份未核实'
    else:
        out['anchor']=days[anchor]
        avg('avwap',anchor+1)

    out['raw']=100*(last[4]/bars[-21]['close']-1)
    old=None
    series=[]
    scale=1
    for i in range(end-20,end+1):
        r=match(i)
        if not r:
            why['adj']=days[i]+' 分月链与主连未对齐'
            return out
        if old and old!=r[0]:
            if old!=r[7] or not positive(r[8]):
                why['adj']=days[i]+' 缺同日旧月开盘'
                return out
            scale*=r[8]/r[1]
            out['roll'].append([days[i],old,r[0],r[8],r[1]])
        series.append(r)
        old=r[0]
    out['adj']=100*((1+out['raw']/100)*scale-1)
    out['match']='量仓一致' if all(r[9] for r in series) else '含唯一四价匹配'
    def metrics(b):
        closes=[r[3] for r in b]
        ranges=[max(x[1],p[3])-min(x[2],p[3]) for p,x in zip(b,b[1:])]
        return [out['raw'] if b is raw else out['adj'],mean(closes[-20:]),mean(ranges[-14:]),
                min(r[2] for r in b[:-1]),max(r[1] for r in b[:-1])]
    raw=[r[1:5] for r in series]
    adjusted=[]
    ratio=1/scale
    for i,r in enumerate(series):
        if i and r[0]!=series[i-1][0]:
            ratio*=r[8]/r[1]
        adjusted.append([v*ratio for v in r[1:5]])
    for field,before,after in zip(['20 日收益','MA20','ATR14','前低20','前高20'],metrics(raw),metrics(adjusted)):
        if abs(before-after)>1e-6:
            out['affected'].append(field)
    return out


def assemble(day, assets, prior, fetch=False):
    """Re-use checked data, and backfill only real, date-matched historical bars."""
    import json, sys, subprocess
    from pathlib import Path
    from allocation_clock import session_next
    root=Path(__file__).resolve().parents[1]
    seed=json.loads((root/'data/review-seed.json').read_bytes())
    tape=seed['tape']
    zero=seed['zero'] if day=='2026-12-15' else []
    if prior and prior.get('version')==1 and prior.get('day','')<=day:
        for key,v in prior.get('tape',{}).items():
            if key in tape:
                tape[key].update({dt:list(row) for dt,row in v.items()})
        if prior['day']==day:
            zero=prior.get('zero',zero)
    restore_turnover(day,assets,tape,root)
    needs={}
    retry={}
    for a in assets:
        s=a['symbol']
        bars=a.get('daily_candles') or []
        dates=[b['date'] for b in bars[-22:]]
        series=tape.setdefault(s,{})
        if not dates or dates[-1]!=day or a.get('daily_date')!=day:
            continue
        for before,b in zip(dates[:-1],bars[-len(dates)+1:]):
            d=b['date']
            old=series.get(before)
            row=series.get(d)
            bridge=old and row and old[0]!=row[0] and (old[0]!=row[7] or not positive(row[8]))
            if (row and not bridge and not row[6] and a['exchange']=='DCE'
                    and d in dates[-2:] and row[1:5]==[b[k] for k in OHLC]
                    and row[0][:-4]==s[:-1] and row[0][-4:].isdigit()):
                retry[(row[0],d)]=(row,a['multiplier'])
                continue
            if row and not bridge and (d!=day or row[6] or d<='2026-12-15'):
                continue
            needs.setdefault(d,[]).append(dict(previous=before,prices=[b[k] for k in OHLC],
                symbol=s,exchange=a['exchange'],rep=(a.get('move_watch') or {}).get('contract')))
    if fetch:
        # Already matched the month and OHLC. Recheck the amount only, not
        # the entire futures chain. Never fetch more than two sessions.
        if retry:
            from concurrent.futures import ThreadPoolExecutor
            from tools.close_feed import east,ERRORS
            def amount(key):
                try:return east(key[0],'DCE',key[1])
                except ERRORS:return None
            with ThreadPoolExecutor(3) as pool:
                for (row,mult),bar in zip(retry.values(),pool.map(amount,retry)):
                    fill_turnover(row,bar,mult,'east')
        # Prioritise this close, plus at most one missing session per ordinary update.
        for d in sorted(sorted(needs)[-2:]):
            job=dict(day=d,inputs=needs[d],tape=tape)
            try:
                proc=subprocess.run([sys.executable,'-B','-m','tools.close_feed'],cwd=root,
                    input=json.dumps(job).encode(),capture_output=True,timeout=36,check=True)
                points,z=json.loads(proc.stdout)
                if d==day:
                    zero=sorted(set(zero+z))
                for key,row in points.items():
                    if not row:
                        continue
                    existing=tape[key].get(d)
                    if existing:
                        if row[:6]!=existing[:6]:
                            continue
                        if not row[6]:
                            row[6],row[10]=existing[6],existing[10]
                        if not row[8]:
                            row[7:9]=existing[7:9]
                    tape[key][d]=row
            except (subprocess.SubprocessError,ValueError,OSError):
                print('::warning::观察数据源未齐，保留已核实部分 '+d)
    restore_turnover(day,assets,tape,root)
    result={}
    for a in assets:
        s=a['symbol']
        dates=[b['date'] for b in (a.get('daily_candles') or [])[-21:]]
        keep=tape[s]={k:v for k,v in tape[s].items() if k<=day and (not dates or k>=dates[0])}
        obs=calculate(day,a,keep)
        if any(session_next(x)!=y for x,y in zip(dates,dates[1:])):
            for field in FIELDS:
                obs[field]=None
                obs['why'][field]='交易日历或连续日 K 未核齐'
            obs['roll']=[]
        result[s]=obs
    return dict(day=day,version=1,rows=result,tape=tape,zero=zero)
