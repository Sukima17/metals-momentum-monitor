"""Day-scoped, read-only collection. Never calls a scanner, a signal or an account writer."""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

from refresh_control import TZ, trading
from momentum_monitor import EASTMONEY_WEIGHTED_CODES as CODES, atomic_json, load_config
from style_interest import fetch as weighted
from tools.interest_close import fetch, contracts, from_tables, from_style

# 2026-11-06..12-17: independently matched all available vendor observations,
# including 1-, 5- and 20-session changes. No implied DCE daily-table support.
DIRECT = frozenset('CU0 AL0 PB0 ZN0 NI0 SN0 AU0 AG0 RB0 HC0 SS0 LC0'.split())
EXCHANGES = ('SHFE','CZCE','GFEX')
CACHE = Path('.early-oi')
ERRORS = (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, RuntimeError)


def calendar(day):
    d=date.fromisoformat(day)
    if not trading(d):raise ValueError('非交易日')
    dates=[]
    while len(dates)<21:
        if trading(d):dates.append(d.isoformat())
        d-=timedelta(days=1)
    return dates[::-1]


def slot(now):
    local=now.astimezone(TZ)
    hm=local.strftime('%H:%M')
    if trading(local.date()) and '16:00'<=hm<'18:00':
        return 'first' if hm<'16:35' else 'second'
    return ''


def valid_table(venue,day,raw):
    if venue=='SHFE':
        doc=json.loads(raw)
        if not str(doc.get('o_year_num','')).strip().isdigit() or int(doc['o_year_num'])<=0:
            raise ValueError('未出结算期号')
    elif venue=='GFEX':
        doc=json.loads(raw)
        if str(doc['code'])!='0' or doc['param']['trade_type']!=['0']:
            raise ValueError('非期货行情')
    elif venue=='CZCE':
        lines=raw.decode('utf-8-sig').splitlines()
        if '期货每日行情' not in lines[0] or not lines[1].split('|')[10].strip().startswith('持仓量'):
            raise ValueError('持仓列不匹配')
    return contracts(venue,day,raw)


def read(path):
    try:
        doc=json.loads(path.read_bytes())
        if isinstance(doc,dict):return doc
    except ERRORS:pass
    return {}


def download_table(key,folder,download=fetch,*,today):
    venue,dt=key
    f=folder/(venue+'.raw')
    try:
        if dt==today and f.is_file():
            rows=valid_table(venue,dt,f.read_bytes())
            if rows:return rows
    except ERRORS:pass
    try:
        b=download(key)
        rows=valid_table(venue,dt,b)
        if rows:
            if dt==today:f.write_bytes(b)
            return rows
    except ERRORS as e:
        print('交易所日表待核',venue,dt,type(e).__name__,flush=True)
    return {}


def choose(symbol,dates,tables,series):
    daily=from_tables(symbol,dates,tables) if tables else None
    quote=from_style(symbol,dates,dict(code=CODES[symbol],rows=sorted(series.items())))
    for t in [dates[0]]+dates[-6:]:
        legs=tables.get(t)
        if legs and t in series and sum(legs.values())!=series[t]:
            return None,'conflict'
    if daily and quote:
        return daily,'cross_checked'
    # The old CZCE vendor history disagrees on multiple days, so an
    # unavailable official table must not promote the vendor by itself.
    if symbol in ('SF0','SM0'):return None,'missing'
    if daily and symbol in DIRECT:return daily,'exchange'
    if quote:return quote,'weighted'
    return None,'missing'

def history(folder,day):
    # The bootstrap file contains independently subtotal-checked historical
    # months. Never use the bootstrap or cached history as today's observation.
    source=read(Path(__file__).resolve().parents[1]/'data'/'oi-history-20261217.json')
    source.update(read(folder/'history.json'))
    dates=calendar(day)
    return {d:r for d,r in source.items() if dates[0]<=d<day}


def unpack(row,venue,specs):
    result={}
    for s,v in specs.items():
        if v!=venue:continue
        try:
            n,legs=row[s]
            if (type(n) is not int or n<=0 or len(legs)<2 or
                any(not m.isdigit() or len(m) not in (3,4) or not 1<=int(m[-2:])<=12 or
                    type(q) is not int or q<0 for m,q in legs.items()) or n!=sum(legs.values())):continue
            result[s]={s[:-1]+m:q for m,q in legs.items()}
        except ERRORS:pass
    return result


def published(day):
    """Reuse dated vendor history only. Never compare an exchange fallback to itself."""
    from tools.site_inventory import remote,sha
    try:
        audit=json.loads(remote('site-audit.json'))
        if audit.get('expected')!=day:return {}
        name='style-interest-data.js'
        b=remote(name)
        if sha(b)!=audit['files'][name]:return {}
        raw=json.JSONDecoder().raw_decode(b.decode().split('=',1)[1].lstrip())[0]['assets']
        return {s:{dt:n for dt,n in x['rows'] if dt not in x.get('monthlyDays',[]) and
                    dt>max(x.get('shfeThrough',''),x.get('sinaThrough',''))}
                for s,x in raw.items() if x.get('code')==CODES.get(s)
                and len(x['rows'])==len(dict(x['rows']))}
    except ERRORS:return {}


def compute(day,folder,*,probe=False,download=fetch,reader=weighted,existing=None):
    dates=calendar(day)
    need=[dates[0]]+dates[-6:]
    folder.mkdir(parents=True,exist_ok=True)
    specs={a['symbol']:a['exchange'] for a in load_config()['assets']}
    prior=read(folder/'observations.json')
    previous=prior.get('entries',{}) if prior.get('day')==day and not probe else {}
    archive=history(folder,day)
    def daily(k):
        venue,dt=k
        group=unpack(archive.get(dt,{}),venue,specs)
        if dt==day or len(group)!=list(specs.values()).count(venue):
            group.update(download_table(k,folder,download,today=day))
        return k,group
    def vendor(s):
        try:
            values=(existing or {}).get(s,{})
            if not all(type(values.get(t)) is int and values[t]>0 for t in need):
                values=reader(CODES[s],date.fromisoformat(day))
            if all(type(values.get(t)) is int and values[t]>0 for t in need):
                return s,{t:values[t] for t in need}
        except ERRORS as err:
            print('加权日线待核',s,type(err).__name__,flush=True)
        return s,{}
    venues={v for s,v in specs.items() if v in EXCHANGES and s not in previous}
    with ThreadPoolExecutor(4) as pool:
        tables=dict(pool.map(daily,[(v,dt) for dt in reversed(need) for v in sorted(venues)]))
    for (venue,dt),rows in tables.items():
        for s,legs in rows.items():
            if specs.get(s)==venue:
                archive.setdefault(dt,{})[s]=[sum(legs.values()),{k[len(s)-1:]:n for k,n in legs.items()}]
    atomic_json(folder/'history.json',archive)
    by_sym={s:{t:tables.get((v,t),{}).get(s,{}) for t in need} for s,v in specs.items()}
    # One vendor read only where no independently qualified exchange record is available.
    wanted=[s for s in specs if s not in previous and
            (probe or s not in DIRECT or not from_tables(s,dates,by_sym[s]))]
    with ThreadPoolExecutor(3) as pool:quotes=dict(pool.map(vendor,wanted))
    entries={};status={}
    for s,venue in specs.items():
        if s in previous:
            entries[s]=previous[s]
            status[s]=previous[s]['basis']
            continue
        quote=quotes.get(s) or (existing or {}).get(s,{})
        quote={t:quote[t] for t in need if t in quote}
        rec,kind=choose(s,dates,by_sym[s],quote)
        status[s]=kind
        if rec:
            entries[s]=dict(basis=kind,observed=datetime.now(TZ).isoformat(timespec='seconds'),
                            quote=quote,total=rec['total_hold'])
        if probe:
            prov=quotes.get(s,{})
            diffs=[t for t in need if prov.get(t) and by_sym[s].get(t) and prov[t]!=sum(by_sym[s][t].values())]
            print(s,kind,'匹配日数',sum(bool(prov.get(t)) and sum(by_sym[s][t].values())==prov.get(t) for t in need),'差异日',diffs)
    out=dict(day=day,dates=dates,entries=entries,status=status)
    atomic_json(folder/'observations.json',out)
    info=f"{day} 总持仓数据核齐 {len(entries)}/{len(specs)}，直连 {sum(k in ('exchange','cross_checked') for k in status.values())}，仅加权 {sum(k=='weighted' for k in status.values())}，冲突 {[s for s,k in status.items() if k=='conflict']}，待核 {[s for s,k in status.items() if k=='missing']}"
    print(info,flush=True)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a',encoding='utf8') as f:
            print(info+'（采集结果，不是发布或成交回执）',file=f)
            for s,v in entries.items():print(f"- {s} {v['basis']}：{v['total']} 手，{v['observed']}",file=f)
    return out

def samples(assets,day,now,folder=CACHE):
    """Revalidate symbol, observations, local session dates and raw subtotals before use."""
    state=read(folder/'observations.json')
    if state.get('day')!=day or now.astimezone(TZ).date().isoformat()!=day:return {}
    dates=calendar(day)
    if state.get('dates')!=dates:return {}
    archive=history(folder,day)
    specs={a['symbol']:a['exchange'] for a in load_config()['assets']}
    records={};tables={}
    for a in assets:
        s=a['symbol']
        info=state.get('entries',{}).get(s)
        if not info or a.get('daily_date')!=day or dates!=[b['date'] for b in a['daily_candles'][-21:]]:continue
        try:
            seen=datetime.fromisoformat(info['observed'])
            if seen.tzinfo is None or seen>now or not slot(seen) or seen.astimezone(TZ).date().isoformat()!=day:continue
            v=a['exchange']
            if v!=specs.get(s):continue
            legs={}
            if info['basis']!='weighted':
                for t in [dates[0]]+dates[-6:]:
                    if (v,t) not in tables:
                        tables[v,t]=(valid_table(v,t,(folder/(v+'.raw')).read_bytes())
                                     if t==day else unpack(archive.get(t,{}),v,specs))
                    legs[t]=tables[v,t].get(s,{})
            rec,kind=choose(s,dates,legs,info['quote'])
            if rec and rec['total_hold']==info['total'] and kind==info['basis']:
                records[s]=dict(rec,observed_at=info['observed'],verification=kind)
        except ERRORS:continue
    return records


def can_overlay(now,receipt):
    day=now.astimezone(TZ).date().isoformat()
    r=receipt or {}
    return bool(slot(now) and r.get('market_day')==r.get('expected')==r.get('book_day')==day
                and r.get('close_complete') is True and r.get('freeze_complete') is True and
                (r.get('research',{}).get('source_gaps') or {}).get('品种总持仓'))


def collect_slot(now, folder=CACHE):
    key=slot(now)
    if not key:return {}
    day=now.date().isoformat()
    data=read(folder/'observations.json')
    if data.get('day')!=day:data={}
    attempts=data.get('attempts',[])
    result={}
    if (key not in attempts and now.hour==16
            and len(data.get('entries',{}))<len(load_config()['assets'])):
        data=compute(day,folder,existing=published(day))
        data['attempts']=[*attempts,key]
        atomic_json(folder/'observations.json',data)
        result['store']='yes'
    missing=set(os.environ.get('GAPS','').split(','))
    ready=[a['symbol'] for a in load_config()['assets']
           if a['id'] in missing and a['symbol'] in data.get('entries',{})]
    if ready:
        print('早批拟补充',ready)
        result['publish']='yes'
    return result


if __name__=='__main__':
    now=datetime.now(TZ)
    if sys.argv[1]=='slot':
        print(slot(now))
    elif sys.argv[1]=='capture':
        result=collect_slot(now)
        with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf8') as f:
            for k,v in result.items():print(f'{k}={v}',file=f)
    elif sys.argv[1]=='compare':
        from refresh_control import expected_close
        day=os.environ['DAY']
        if day!=date.fromisoformat(day).isoformat() or day>expected_close(now):
            raise ValueError('仅允许已收盘的交易日')
        compute(day,CACHE,probe=True,existing=published(day))
