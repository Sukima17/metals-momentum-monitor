"""As-of total OI. Sum the full universe separately at each historical date."""
import json
import re
from datetime import datetime
from pathlib import Path
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from momentum_monitor import EASTMONEY_WEIGHTED_CODES, valid_daily_oi
from style_interest import read_script


def contracts(venue,day,raw):
    d=day.replace('-','')
    groups=defaultdict(list)
    if venue=='CZCE':
        lines=raw.decode('utf-8-sig').splitlines()
        if day not in lines[0]:raise ValueError('CZCE report date')
        root=None
        for line in lines[1:]:
            row=[v.strip() for v in line.split('|')]
            match=re.fullmatch(r'([A-Z]+)(\d{3,4})',row[0])
            if match:
                root,month=match.groups()
                groups[root].append((month,row[10].replace(',','')))
            elif row[0]=='小计' and root:
                groups[root].append(('小计',row[10].replace(',','')))
                root=None
    elif venue=='SHFE':
        doc=json.loads(raw)
        if str(doc['report_date'])!=d:raise ValueError('SHFE report date')
        for row in doc['o_curinstrument']:
            root=row['PRODUCTID'].split('_')[0].strip().upper()
            groups[root].append((str(row['DELIVERYMONTH']).strip(),row['OPENINTEREST']))
    elif venue=='GFEX':
        doc=json.loads(raw)
        if doc['param']['trade_date']!=[d]:raise ValueError('GFEX report date')
        for row in doc['data']:
            root=row['varietyOrder'].strip().upper()
            month='小计' if not row['delivMonth'] and row['variety'].endswith('小计') else str(row['delivMonth'])
            groups[root].append((month,row['openInterest']))
    else:raise ValueError(venue)
    result={}
    for root,rows in groups.items():
        if not root or not all(str(v).isdigit() for _,v in rows):continue
        legs={root+m:int(v) for m,v in rows if re.fullmatch(r'\d{3,4}',m)}
        totals=[int(v) for m,v in rows if m=='小计']
        if len(legs)>=2 and len(legs)+1==len(rows) and totals==[sum(legs.values())]:
            result[root+'0']=legs
    return result


def changes(days,series):
    if len(days)!=21 or days!=sorted(set(days)):return None
    required=[days[0]]+days[-6:]
    if not all(type(series.get(d))==int and series[d]>0 for d in required):return None
    end=series[days[-1]]
    pct=lambda n:100*(end/series[days[-1-n]]-1)
    return dict(as_of=days[-1],day=pct(1),week=pct(5),month=pct(20),week_dates=days[-6:],
                coverage_pct=100.,total_hold=end,oi_totals={d:series[d] for d in required})


def from_style(symbol,days,entry):
    code=EASTMONEY_WEIGHTED_CODES.get(symbol)
    if not code or entry.get('code')!=code:return None
    rows=entry.get('rows') or []
    series=dict(rows)
    if len(series)!=len(rows) or set(entry.get('monthlyDays',[])).intersection(days):return None
    record=changes(days,series)
    if record:
        return dict(record,mode='weighted_contract',series_code=code,contract_count=None,
                    constituents=[],source='东方财富期货加权合约日线',method='复用同日已核验的品种加权持仓记录')


def from_tables(symbol,days,tables):
    record=changes(days,{d:sum(legs.values()) for d,legs in tables.items()})
    if not record:return None
    legs=tables[days[-1]]
    base=tables[days[-6]]
    rows=[dict(symbol=k,name=k,latest_hold=v,as_of=days[-1],share_pct=100*v/record['total_hold'],
               week_change_pct=100*(v/base[k]-1) if base.get(k) else None) for k,v in sorted(legs.items())]
    return dict(record,mode='aggregate_all_contracts',contract_count=len(legs),constituents=rows,
                failures=[],source='交易所每日行情',method='各日分月分别加总并核对品种小计，不固定月份样本')


def fetch(key):
    v,day=key
    d=day.replace('-','')
    hdr={'User-Agent':'Mozilla/5.0'}
    if v=='SHFE':
        req=Request(f'https://www.shfe.com.cn/data/tradedata/future/dailydata/kx{d}.dat',headers=hdr)
    elif v=='GFEX':
        req=Request('http://www.gfex.com.cn/u/interfacesWebTiDayQuotes/loadList',
                    data=urlencode(dict(trade_date=d,trade_type=0)).encode(),
                    headers={**hdr,'Referer':'http://www.gfex.com.cn/gfex/rihq/hqsj_tjsj.shtml'})
    elif v=='CZCE':
        req=Request(f'https://www.czce.com.cn/cn/DFSStaticFiles/Future/{d[:4]}/{d}/FutureDataDaily.txt',headers=hdr)
    else:raise ValueError(v)
    with urlopen(req,timeout=10) as r:return r.read()


def observed(day,now):
    path=Path(__file__).resolve().parents[1]/'data'/'oi-evidence'/(day+'.json')
    if path.exists():
        data=json.loads(path.read_bytes())
        stamp=datetime.fromisoformat(data['observed_at'])
        if data['day']==day==stamp.date().isoformat() and stamp<=now and stamp.hour>=15:
            return data
    return {}


def collect(site,assets,day,download=fetch,*,archive=None):
    archive=archive or {}
    f=site/'style-interest-data.js'
    style=read_script(f).get('assets',{}) if f.exists() else {}
    result={};pending={};requests=set()
    for a in assets:
        s=a['symbol']
        if a.get('daily_date')!=day or valid_daily_oi(a.get('position_changes'),day):continue
        days=[x['date'] for x in a['daily_candles'][-21:]]
        if len(days)!=21 or days[-1]!=day:continue
        venue=a.get('exchange')
        saved=archive.get('contracts',{}).get(s)
        rec=None
        if saved and all(len(legs)>=2 and all(re.fullmatch(s[:-1]+r'\d{3,4}',k)
                        and type(n)==int and n>=0 for k,n in legs.items()) for legs in saved.values()):
            rec=from_tables(s,days,saved)
        if not rec and venue!='CZCE':
            rec=from_style(s,days,style.get(s,{})) or from_style(s,days,archive.get('weighted',{}).get(s,{}))
        if rec:
            result[s]=rec
            continue
        if venue in ('SHFE','GFEX','CZCE'):
            pending[s]=venue,days
            requests.update((venue,d) for d in [days[0]]+days[-6:])

    def daily(key):
        try:return key,contracts(*key,download(key))
        except (ValueError,KeyError,TypeError,IndexError,OSError) as exc:
            print('持仓日表待核',*key,type(exc).__name__)
            return key,{}
    with ThreadPoolExecutor(4) as pool:
        tables=dict(pool.map(daily,sorted(requests)))
    for s,(v,days) in pending.items():
        rec=from_tables(s,days,{d:tables[v,d].get(s,{}) for d in [days[0]]+days[-6:]})
        if rec:result[s]=rec
    return result
