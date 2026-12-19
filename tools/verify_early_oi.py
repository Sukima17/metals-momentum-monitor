"""Replay on a temporary copy of the active, audited public site only; no account writer."""
import json
import os
from pathlib import Path
from datetime import datetime
from tempfile import TemporaryDirectory
from concurrent.futures import ThreadPoolExecutor

from refresh_control import TZ, PAYLOADS
from tools.early_oi import CACHE, read, samples, calendar
from tools.oi_overlay import attach_cached
from tools.site_inventory import remote,sha
from momentum_monitor import atomic_json
from site_health import audit


def replay(site,day,folder=CACHE):
    packet=read(folder/'observations.json')
    assert packet['day']==day and packet['dates']==calendar(day)
    data=read(site/'latest.json')
    receipt=read(site/'refresh-status.json')
    assert receipt['expected']==day and receipt['market_day']==day
    for n in PAYLOADS:assert sha((site/n).read_bytes())==receipt['sha256'][n],n
    assert receipt['freeze_complete'] and receipt['close_complete']
    assert receipt['account_receipt']['marked']==23
    now=datetime.fromisoformat(day+'T17:59:59').replace(tzinfo=TZ)
    verified=samples(data['assets'],day,now,folder)
    assert len(verified)==len(packet['entries'])>0
    print('缓存核验',day,len(verified),packet['attempts'],packet['status'])
    expected={}
    for a in data['assets']:
        symbol=a['symbol']
        rec=a['position_changes']
        if symbol in verified:
            assert rec['as_of']==day
            expected[symbol]=rec
            a['position_changes']={}
    hashes={n:sha((site/n).read_bytes()) for n in PAYLOADS[1:]+('selective-forward.json',)}
    atomic_json(site/'latest.json',data)
    receipt['sha256']['latest.json']=sha((site/'latest.json').read_bytes())
    receipt['run']=os.environ['GITHUB_RUN_ID']
    receipt['intent']='auto'
    receipt['research']=audit(site,day)
    atomic_json(site/'refresh-status.json',receipt)
    assert attach_cached(site,now,folder)
    assert not attach_cached(site,now,folder)
    output=read(site/'latest.json')
    result=read(site/'refresh-status.json')
    assert result['account_receipt']==receipt['account_receipt']
    assert data['paper_trading']==output['paper_trading']
    for name,h in hashes.items():assert sha((site/name).read_bytes())==h,name
    for a in output['assets']:
        s=a['symbol']
        if s not in expected:continue
        for k in ('total_hold','oi_totals','day','week','month'):
            assert a['position_changes'][k]==expected[s][k],(s,k)
    print('同批核对通过',len(expected),'个品种，总手数与1/5/20日变化无差异；账户、冻结与历史无变化')


def remote_check(day):
    assert day==read(CACHE/'observations.json')['day']
    manifest=json.loads(remote('site-audit.json'))
    assert manifest['expected']==day
    with TemporaryDirectory() as root:
        site=Path(root)/'preview'
        site.mkdir()
        def restore(name):
            blob=remote(name)
            assert sha(blob)==manifest['files'][name],name
            (site/name).write_bytes(blob)
        names=PAYLOADS+('refresh-status.json','selective-forward.json','performance-report.json',
              'cta-data.js','cta-insights-data.js','style-interest-data.js','style-observations.js','style-model-closes.js')
        with ThreadPoolExecutor(3) as pool:list(pool.map(restore,names))
        replay(site,day)


if __name__=='__main__':
    remote_check(os.environ['DAY'])
