"""Copy authenticated-host opening observations only; refuse changed files and timestamps."""
import json, re, sys
from datetime import datetime
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from month_cloud import opening_slot
from month_data import ASSETS,TZ

def merge(source,dest,day,slot):
    hour={'open-day':9,'open-night':21}[slot]
    pair=opening_slot(datetime.fromisoformat(day).replace(tzinfo=TZ),hour)
    if not pair:raise ValueError('no verified opening session')
    anchor,trade_day=pair; count=0
    for f in source.glob('*/*.json'):
        root=f.name.split('-')[0]
        if (root not in ASSETS or f.is_symlink() or f.parent.is_symlink() or f.parent.name!=trade_day or
            f.name!=f'{root}-{anchor:%Y%m%d%H%M}.json'):raise ValueError('wrong slot or instrument')
        raw=f.read_bytes(); qs=json.loads(raw)['quotes']
        if not qs:raise ValueError('empty evidence')
        for q in qs:
            t=datetime.fromisoformat(q['timestamp']);seen=datetime.fromisoformat(q['observed_at'])
            if not (q['event']=='session_open' and q['trade_date']==trade_day and re.fullmatch(root+r'\d{3,4}',q['contract'])
                    and 0<=(t-anchor).total_seconds()<=5 and 0<=(seen-t).total_seconds()<=30
                    and 0<q['bid']<=q['ask'] and min(q['bid_qty'],q['ask_qty'])>0):
                raise ValueError('wrong date, late or unusable quote')
        dst=dest/trade_day/f.name;dst.parent.mkdir(parents=True,exist_ok=True)
        try:
            with dst.open('xb') as stream:stream.write(raw)
        except FileExistsError:
            if dst.read_bytes()!=raw:raise ValueError('conflicting opening evidence: '+f.name)
        count+=1
    if not count:raise ValueError('no opening quotes to sync')
    return count
if __name__=='__main__':
    print('verified opening files:',merge(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3],sys.argv[4]))
