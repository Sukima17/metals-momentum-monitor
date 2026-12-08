"""One-time promotion of the reviewed shadow evidence, never the production state tree."""
import argparse,gzip,hashlib,json,re
from pathlib import Path
from month_cloud import BASE,START,POLICY,verify
from month_data import ASSETS,ROOT,HERE,write_once

def seed(destination,archive):
    # A dedicated empty orphan checkout; no bulk copy of state, caches or other projects.
    if (destination/'report.json').exists() or not (destination/'.git').exists():
        raise ValueError('expected a new empty state checkout')
    report=json.loads((HERE/'dist/month-shadow-data.json').read_text(encoding='utf8'));verify(report)
    if report['asof']!=BASE:raise ValueError('unexpected reviewed snapshot')
    assets=set(ASSETS);shfe={r for r,a in ASSETS.items() if a['exchange']=='SHFE'}
    fields='PRODUCTGROUPID DELIVERYMONTH OPENPRICE HIGHESTPRICE LOWESTPRICE CLOSEPRICE VOLUME OPENINTEREST SETTLEMENTPRICE'.split()
    target=destination/'archive';target.mkdir()
    for fn in sorted(archive.glob('kx????????.json.gz')):
        if fn.name[:10]>'kx'+BASE.replace('-',''):continue
        original=fn.read_bytes()
        raw=json.loads(gzip.decompress(original))
        rows=[{k:v.get(k) for k in fields} for v in raw['o_curinstrument']
              if str(v.get('PRODUCTGROUPID','')).strip().upper() in shfe and re.fullmatch(r'\d{4}',str(v.get('DELIVERYMONTH','')).strip())]
        if not rows:continue
        compact=dict(report_date=raw.get('report_date'),original_sha256=hashlib.sha256(original).hexdigest(),o_curinstrument=rows)
        (target/fn.name).write_bytes(gzip.compress(json.dumps(compact,separators=(',',':')).encode(),mtime=0))
    if len(list(target.glob('kx*.gz')))+1 != report['source_days']:raise ValueError('incomplete archive')
    evidence=destination/'evidence'
    rel=Path('frozen',START,POLICY,BASE+'.json')
    checkpoint=json.loads((ROOT/rel).read_text(encoding='utf8'))
    for acct,item in report['results']['strict'].items():
        if checkpoint['world'][acct]!=item['books']:raise ValueError('seed != reviewed strict book')
    write_once(evidence/rel,checkpoint)
    for r in assets:
        rel=Path('chains',BASE,r+'.json');doc=json.loads((ROOT/rel).read_text(encoding='utf8'))
        if doc['date']!=BASE or doc['root']!=r or not doc['complete']:raise ValueError('incomplete chain')
        write_once(evidence/rel,{k:doc[k] for k in ('date','root','source','observed_at','complete','contracts')})
    for fn in sorted((ROOT/'vendor'/BASE).glob('*.json')):
        doc=json.loads(fn.read_text(encoding='utf8'));s=doc['contract'];tf=doc['timeframe']
        if not re.fullmatch(r'[A-Z]+\d{3,4}',s) or re.match(r'[A-Z]+',s)[0] not in assets or tf not in ('daily','60') or fn.name!=f'{s}-{tf}.json':
            raise ValueError('unexpected market data')
        write_once(evidence/'vendor'/BASE/fn.name,{k:doc[k] for k in ('contract','timeframe','observed_at','source','bars')})
    write_once(destination/'report.json', report)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('destination',type=Path);p.add_argument('archive',type=Path)
    a=p.parse_args();seed(a.destination,a.archive)
