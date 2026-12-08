"""Read-only source adapters and append-only local market evidence. Never imports a live book."""
import argparse,csv,gzip,hashlib,json,math,re,sys,time,tempfile,os
from concurrent.futures import ThreadPoolExecutor
from datetime import date,datetime,timedelta
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.parse import urlencode
from zoneinfo import ZoneInfo
import momentum_monitor as m

HERE=Path(__file__).resolve().parent
ROOT=Path(os.environ.get('MONTH_SHADOW_EVIDENCE',HERE/'state'/'month-shadow-evidence'))
TZ=ZoneInfo('Asia/Shanghai')
CFG=json.loads((HERE/'config.json').read_text(encoding='utf8'))
ASSETS={a['symbol'][:-1]:a for a in CFG['assets']}
def num(v):
    try:
        n=float(str(v).replace(',',''));return n if math.isfinite(n) else None
    except (ValueError,TypeError):return None
def write_once(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():return
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf8',dir=path.parent,delete=False) as f:
        tmp=Path(f.name);json.dump(data,f,ensure_ascii=False,separators=(',',':'),allow_nan=False)
    try:
        try:os.link(tmp,path)
        except FileExistsError:pass
    finally:tmp.unlink(missing_ok=True)
def normalized(o,h,l,c,v,oi,settle=None):
    o,h,l,c,v,oi,st=map(num,(o,h,l,c,v,oi,settle))
    # Preserve a listed contract even if it has no valid opening trade.
    return dict(open=o,high=h,low=l,close=c,volume=v,hold=oi,settle=st)
def cleanbar(b):
    return bool(b and all(isinstance(b.get(k),(float,int)) and math.isfinite(b[k]) and b[k]>0 for k in ('open','high','low','close','volume')) and b['low']<=min(b['open'],b['close'])<=max(b['open'],b['close'])<=b['high'])
def read_archive(folder,asof):
    chains={};sources={}
    for path in sorted(folder.glob('kx????????.json.gz')):
        day=date.fromisoformat(path.name[2:10]).isoformat()
        if day>asof:continue
        with gzip.open(path,'rt',encoding='utf8') as f:doc=json.load(f)
        if str(doc.get('report_date','')).replace('-','') not in (day.replace('-',''),'', 'None'):
            raise ValueError('SHFE trade date mismatch: '+str(path))
        groups={}
        for r in doc['o_curinstrument']:
            root=str(r.get('PRODUCTGROUPID','')).strip().upper()
            ym=str(r.get('DELIVERYMONTH','')).strip()
            if root not in ASSETS or ASSETS[root]['exchange']!='SHFE' or not re.fullmatch(r'\d{4}',ym):continue
            symbol=root+ym
            groups.setdefault(root,{})[symbol]=normalized(*[r.get(k) for k in ('OPENPRICE','HIGHESTPRICE','LOWESTPRICE','CLOSEPRICE','VOLUME','OPENINTEREST','SETTLEMENTPRICE')])
        if groups:
            chains[day]=groups;sources[day]={'SHFE':{'source':'SHFE kx daily (archived)','file':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}}
    for p in sorted((ROOT/'chains').glob('*/*.json')):
        doc=json.loads(p.read_text(encoding='utf8'));day=doc['date'];root=doc['root']
        if day>asof or root in chains.get(day,{}) or not doc.get('complete'):continue
        chains.setdefault(day,{})[root]=doc['contracts'];sources.setdefault(day,{})[root]={'source':doc['source'],'observed_at':doc['observed_at'],'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
    return chains,sources
def live_chain(root,day,now):
    if now.strftime('%Y-%m-%d')!=day or not '15:05'<=now.strftime('%H:%M')<'20:55':
        return '未到当日收盘归档窗口；禁止用今日链回填昨日'
    node=m.SINA_MARKET_NODES.get(root+'0')
    if not node:return 'no node'
    path=ROOT/'chains'/day/(root+'.json')
    if path.exists():return 'archived'
    raw=[]
    for page in range(1,6):
        u=m.SINA_CONTRACT_TABLE_ENDPOINT+'?'+urlencode(dict(page=page,num=50,sort='symbol',asc=1,node=node,base='futures'))
        data=json.loads(m.request_text(u))
        if not isinstance(data,list):raise ValueError('invalid contract table')
        raw+=data
        if len(data)<50:break
    else:raise ValueError('cannot verify complete pagination')
    contracts={}
    for r in raw:
        sym=str(r.get('symbol','')).upper()
        if not re.fullmatch(root+r'\d{3,4}',sym):continue
        if r.get('tradedate')!=day:
            if (num(r.get('position')) or 0)>0:raise ValueError('stale member '+sym)
            continue
        if sym in contracts:raise ValueError('duplicate member '+sym)
        contracts[sym]=normalized(*[r.get(k) for k in ('open','high','low','trade','volume','position','settlement')])
    if not any(cleanbar(b) for b in contracts.values()):raise ValueError('no confirmed dated months')
    write_once(path,dict(date=day,root=root,source=m.SINA_CONTRACT_TABLE_ENDPOINT,observed_at=now.isoformat(),complete=True,contracts=contracts))
    return len(contracts)
def bars_cache(contract,tf,vintage):
    path=ROOT/'vendor'/vintage/(contract+'-'+tf+'.json')
    if path.exists():return json.loads(path.read_text(encoding='utf8'))['bars']
    bars=(m.fetch_sina_daily_bars(contract,datetime.now(TZ),2) if tf=='daily' else m.fetch_sina_minute_bars(contract,tf))
    if not bars:raise ValueError('empty')
    if os.environ.get('MONTH_SHADOW_REQUIRE_FRESH')=='1':
        stamp=str(bars[-1]['datetime']).replace('T',' ')
        if stamp[:10]!=vintage or (tf=='60' and stamp!=vintage+' 15:00:00'):
            raise ValueError('complete close not published yet; do not cache stale data')
    write_once(path,dict(contract=contract,timeframe=tf,observed_at=datetime.now(TZ).isoformat(),source=m.SINA_DAILY_ENDPOINT if tf=='daily' else m.SINA_ENDPOINT,bars=bars))
    return bars
def retrieve(jobs):
    errors=[]
    def one(args):
        try:bars_cache(*args)
        except Exception as e:errors.append((args[0],args[1],str(e)[:100]))
    with ThreadPoolExecutor(4) as ex:list(ex.map(one,jobs))
    print('vendor jobs',len(jobs),'unavailable',len(errors),errors[:5],flush=True)
if __name__=='__main__':
    now=datetime.now(TZ)
    def capture(root):
        try:return root,live_chain(root,now.date().isoformat(),now)
        except Exception as e:return root,str(e)[:120]
    with ThreadPoolExecutor(3) as ex:
        for result in ex.map(capture,ASSETS):print(*result,flush=True)
