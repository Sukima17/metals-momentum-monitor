"""Run at the next actual session open. Archive contemporaneous top-of-book; never invent prior quotes."""
import json,re,sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from urllib.parse import urlencode
from month_data import ASSETS,ROOT,TZ,m,num,write_once
from domestic_sessions import session_day

def capture(root,anchor,trade_day):
    if not trade_day or anchor.hour not in (9,21) or anchor.minute or session_day(anchor,root)!=trade_day:
        return 0
    node=m.SINA_MARKET_NODES[root+'0']
    path=ROOT/'opening'/trade_day/(root+'-'+anchor.strftime('%Y%m%d%H%M')+'.json')
    if path.exists():return 0
    url=m.SINA_CONTRACT_TABLE_ENDPOINT+'?'+urlencode({'page':1,'num':50,'node':node,'base':'futures'})
    rows=json.loads(m.request_text(url));out=[]
    seen=datetime.now(TZ)
    for r in rows:
        if not re.fullmatch(root+r'\d{3,4}',str(r.get('symbol','')).upper()):continue
        if r.get('tradedate')!=trade_day:continue
        try:stamp=datetime.fromisoformat(anchor.date().isoformat()+'T'+r['ticktime']).replace(tzinfo=TZ)
        except (ValueError,TypeError,KeyError):continue
        if not 0<=(stamp-anchor).total_seconds()<=5 or not 0<=(seen-stamp).total_seconds()<=30:continue
        bid,ask,bqty,aqty=[num(r.get(k)) for k in ('bidprice1','askprice1','bidvol1','askvol1')]
        if not all(x and x>0 for x in (bid,ask,bqty,aqty)) or bid>ask:continue
        out.append(dict(contract=r['symbol'].upper(),trade_date=trade_day,timestamp=stamp.isoformat(),observed_at=seen.isoformat(),
                        event='session_open',bid=bid,ask=ask,bid_qty=bqty,ask_qty=aqty,source=url))
    if out:write_once(path,dict(quotes=out))
    return len(out)
if __name__=='__main__':
    now=datetime.now(TZ);anchor=now.replace(minute=0,second=0,microsecond=0)
    if now.hour not in (9,21) or (now-anchor).total_seconds()>30:sys.exit('不在开盘取证窗口；未写入任何填补数据')
    td=session_day(anchor)
    if not td:sys.exit('交易日待核')
    with ThreadPoolExecutor(4) as ex:
        for r,n in zip(ASSETS,ex.map(lambda r:capture(r,anchor,td),ASSETS)):print(r,n)
