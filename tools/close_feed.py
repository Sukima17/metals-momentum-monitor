"""Bounded read-only collector for the close review, never a source of orders."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import re
import sys
from urllib.request import Request, urlopen
from urllib.parse import urlencode

from tools.close_observe import positive, OHLC

KEYS = (*OHLC,'volume','hold')


def update(tape, previous, main, chain, amounts):
    """A matched outright must have the same session and price path. Never splice by date alone."""
    matches = [k for k,x in chain.items() if x[:4]==main[:4] and positive(x[4])]
    exact = [k for k in matches if chain[k]==main]
    if len(exact or matches)!=1:
        return None
    code = (exact or matches)[0]
    old = tape.get(previous,[None])[0]
    leg = chain.get(old)
    old_open = leg[0] if old!=code and leg and positive(leg[4]) and positive(leg[0]) else None
    volume,amount = amounts.get(code,(None,None))
    return [code,*main[:5],amount,old if old_open else None,old_open,bool(exact),volume]


def fetch(url):
    req=Request(url,headers={'User-Agent':'Mozilla/5.0','Referer':'https://quote.eastmoney.com/'})
    with urlopen(req,timeout=5) as r:
        return json.load(r)


def shanghai(day):
    stamp=day.replace('-','')
    doc=fetch(f'https://www.shfe.com.cn/data/tradedata/future/dailydata/kx{stamp}.dat')
    if str(doc['report_date']).replace('-','')!=stamp or int(doc.get('o_year_num') or 0)<=0:
        return {},{},[]
    quotes,amounts,zero={},{},[]
    for x in doc['o_curinstrument']:
        code=x['PRODUCTID'].split('_')[0].strip().upper()+str(x['DELIVERYMONTH']).strip()
        if not re.fullmatch('[A-Z]+[0-9]{4}',code):
            continue
        if x['VOLUME']==0:
            zero.append(code)
        fields=['OPENPRICE','HIGHESTPRICE','LOWESTPRICE','CLOSEPRICE','VOLUME','OPENINTEREST']
        if all(positive(x.get(f)) for f in fields[:5]):
            quotes[code]=[x.get(f) for f in fields]
            if positive(x.get('TURNOVER')):
                amounts[code]=(x['VOLUME'],x['TURNOVER']*10000)
    return quotes,amounts,zero


def east(code,exchange,day):
    venue={'DCE':114,'CZCE':115,'GFEX':225,'SHFE':113}[exchange]
    symbol=code.upper() if exchange=='CZCE' else code.lower()
    args=dict(secid=f'{venue}.{symbol}',klt=101,fqt=0,lmt=2,end=day.replace('-',''),
              fields1='f1,f2,f3,f4,f5,f6',fields2='f51,f52,f53,f54,f55,f56,f57',
              ut='7eea3edcaed734bea9cbfc24409ed989',forcect=1,iscca=1)
    data=fetch('https://push2his.eastmoney.com/api/qt/stock/kline/get?'+urlencode(args))['data']
    if not data or data.get('code','').upper()!=code:
        return None
    matches=[line for line in data['klines'] if line.startswith(day+',')]
    if len(matches)!=1:return None
    _,o,c,h,l,v,amount,*_=matches[0].split(',')
    return list(map(float,[o,h,l,c,v,amount]))

ERRORS=(OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RuntimeError)

def zhengzhou(day):
    stamp=day.replace('-','')
    url=f'https://www.czce.com.cn/cn/DFSStaticFiles/Future/{day[:4]}/{stamp}/FutureDataDaily.txt'
    with urlopen(Request(url,headers={'User-Agent':'Mozilla/5.0'}),timeout=6) as resp:
        lines=resp.read().decode('utf-8-sig').splitlines()
    if day not in lines[0]:
        return {},{},[]
    total,quotes,amounts={},{},{}
    for line in lines[2:]:
        t=[s.strip().replace(',','') for s in line.split('|')]
        m=re.fullmatch(r'([A-Z]+)([0-9]{3})',t[0])
        if not m:
            continue
        root,digits=m.groups()
        volume=float(t[9])
        total[root]=total.get(root,0)+volume
        if volume<=0 or root not in ('SF','SM'):
            continue
        code=root+str((int(day[:4])+(int(digits[0])-int(day[3]))%10)//10%10)+digits
        quotes[code]=[float(t[j]) for j in (2,3,4,5,9,10)]
        amounts[code]=(volume,float(t[12])*10000)
    return quotes,amounts,[k+'0' for k,n in total.items() if n==0]


def guangzhou(day):
    # Supplement only. Require separate Sina contract OHLC and volume below.
    data=urlencode(dict(trade_date=day.replace('-',''),trade_type=0)).encode()
    req=Request('http://www.gfex.com.cn/u/interfacesWebTiDayQuotes/loadList',data=data,
                headers={'User-Agent':'Mozilla/5.0','Referer':'http://www.gfex.com.cn/gfex/rihq/hqsj_tjsj.shtml'})
    with urlopen(req,timeout=6) as r:
        items=json.load(r)['data']
    return {x['varietyOrder'].upper()+str(x['delivMonth']):[x[k] for k in (*OHLC,'volumn','turnover')]
            for x in items if positive(x.get('volumn')) and positive(x.get('turnover'))}


def collect(day, inputs, tape):
    from momentum_monitor import (fetch_sina_daily_bars, fetch_sina_contract_table,
        load_cached_raw_bars, SINA_MARKET_NODES)
    try:
        quotes,amounts,zero=shanghai(day) if any(a['exchange']=='SHFE' for a in inputs) else ({},{},[])
    except ERRORS:
        quotes,amounts,zero={},{},[]
    venues={a['exchange'] for a in inputs}
    if 'CZCE' in venues:
        try:
            q,v,z=zhengzhou(day)
            quotes.update(q)
            amounts.update(v)
            zero.extend(z)
        except ERRORS:
            pass
    try:
        gf=guangzhou(day) if 'GFEX' in venues else {}
    except ERRORS:
        gf={}
    def point(a):
        s=a['symbol']
        root=s[:-1]
        def bar(code):
            try:
                if code==s:
                    try:
                        bars,_=load_cached_raw_bars(s,'daily',1)
                        hit=next((r for r in bars if r['datetime'][:10]==day),None)
                        if hit and [hit[k] for k in OHLC]==a['prices']:
                            return [hit[k] for k in KEYS]
                    except ERRORS:
                        pass
                seq=fetch_sina_daily_bars(code,datetime.fromisoformat(day),minimum=1)
                return next(([r[k] for k in KEYS] for r in seq if r['datetime'][:10]==day),None)
            except ERRORS:
                return None
        main=bar(s)
        if not main or main[:4]!=a['prices'] or not positive(main[4]):
            return s,None
        previous=a['previous']
        history=tape.get(s,{})
        old=history.get(previous,[None])[0]
        pool={k:v for k,v in quotes.items() if k[:-4]==root}
        amounts_here={k:v for k,v in amounts.items() if k in pool}
        def obtain(k):
            if k and k not in pool and re.fullmatch(root+r'[0-9]{4}',k):
                x=bar(k)
                if x:
                    pool[k]=x
        obtain(old)
        obtain(a.get('rep'))
        if not any(v==main for v in pool.values()):
            try:
                for item in fetch_sina_contract_table(SINA_MARKET_NODES[s])[:4]:
                    obtain(item['symbol'])
                    if any(v==main for v in pool.values()):
                        break
            except ERRORS:
                pass
        row=update(history,previous,main,pool,amounts_here)
        if not row:
            return s,None
        if a['exchange']=='SHFE' and row[6] and row[0] in amounts_here:
            row.append('shfe')
        extra=gf.get(row[0])
        if extra and extra[:5]==main[:5] and pool[row[0]][:5]==main[:5]:
            row[6],row[10]=extra[5]*10000,extra[4]
        if not row[6]:
            try:
                k=east(row[0],a['exchange'],day)
                if k and k[:5]==main[:5] and positive(k[5]):
                    row[6],row[10]=k[5],k[4]
                    row.append('east')
            except ERRORS:
                pass
        return s,row

    with ThreadPoolExecutor(5) as pool:
        return dict(pool.map(point,inputs)),zero


if __name__=='__main__':
    print(json.dumps(collect(**json.load(sys.stdin)),allow_nan=False))
