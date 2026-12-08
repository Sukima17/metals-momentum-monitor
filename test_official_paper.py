import json, tempfile, unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from official_paper import project,publish,refresh,read
from paper_transition import audit,verified
from test_paper_transition import fixture
from month_data import ASSETS,CFG
from month_books import book,step,freeze
from test_month_shadow import S,bar,depth
from tools.verify_official import check

def put(p,v):p.write_text(json.dumps(v),encoding='utf8')
def sample():
    j,h,m,d=fixture()
    oldleg={'time':d,'symbol':'CU0','price':111}
    h['position_changes']=[oldleg]
    for b in (h,j['paper_trading']):
        b['history_count']=b['strategies'][0]['trades']=1
    phase=audit(j,h,m,d)
    assert phase['status']=='eligible'
    reports={k:{'books':{'model':book(cash)}} for k,cash in phase['capital'].items()}
    for row in reports.values():step(row['books']['model'],d,{},{})
    roots=[r for r,a in ASSETS.items() if a['id'] in CFG['paper_asset_ids']]
    r=dict(phase=phase,seals=[[d,j['generated_at']]],pool=roots,results={'strict':reports})
    return j,h,m,d,r

class FundedMonth(unittest.TestCase):
    def test_boundary_conservation_and_replay(self):
        j,h,m,d,r=sample();p,a=project(r,j,h)
        self.assertEqual(a['position_changes'],h['position_changes'])
        self.assertEqual(p['strategies'][0]['equity'],j['paper_trading']['strategies'][0]['equity'])
        self.assertFalse(any(k['lots'] for k in p['positions']))
        self.assertEqual([k['equity'] for k in p['individual_forced']['accounts']],
                         [k['equity'] for k in j['paper_trading']['individual_forced']['accounts']])
        b=r['results']['strict']['portfolio']['books']['model'];day='2026-12-09';s='CU2705'
        freeze(b,'CU',d,s,2,'test',10);q=depth(s,1000,day)
        step(b,day,{'CU':{s:bar(1000)}},S,{q['timestamp']:{s:q}})
        r['seals'].append([day,day+'T16:00:00+08:00']);r['held_month_atr']={s:10}
        p,a=project(r,j,h);pos=next(x for x in p['positions'] if x['symbol']=='CU0')
        self.assertEqual((pos['signed_lots'],pos['book_entry_price'],pos['contract_atr']),(2,1011,10))
        self.assertAlmostEqual(pos['holding_pnl_cny'],-110)
        self.assertAlmostEqual(b['equity']-b['initial'],-110-a['position_changes'][0]['fee'])
        self.assertEqual(a['position_changes'][-1],h['position_changes'][0]);self.assertEqual(p['history_count'],2)
        step(b,day,{},S);self.assertEqual(project(r,j,h),(p,a))
    def test_blocked_never_runs_month_engine_or_writes_original(self):
        j,h,m,d,r=sample();m['asof']='2026-12-07'
        with tempfile.TemporaryDirectory() as f,patch('official_paper.run') as engine:
            folder=Path(f);dist=folder/'dist';dist.mkdir()
            for n,v in [('latest.json',j),('paper-history.json',h)]:put(dist/n,v)
            put(folder/'report.json',m);before=[p.read_bytes() for p in [dist/'latest.json',dist/'paper-history.json']]
            refresh(folder,dist,datetime.fromisoformat(j['generated_at']))
            self.assertEqual(before,[p.read_bytes() for p in [dist/'latest.json',dist/'paper-history.json']])
            self.assertEqual(read(dist/'phase-audit.json')['status'],'blocked');engine.assert_not_called()
            self.assertFalse((folder/'official').exists())
    def test_active_restore_and_same_close_is_idempotent(self):
        j,h,m,d,r=sample()
        for x,v in zip(j['assets'],ASSETS.values()):x.update(id=v['id'],operation_view={'votes':[1,2,3,4]})
        with tempfile.TemporaryDirectory() as f,patch('official_paper.run') as engine:
            folder=Path(f);dist=folder/'dist';dist.mkdir();dest=folder/'official';src=dest/'boundary';src.mkdir(parents=True)
            put(dist/'latest.json',j);put(dist/'paper-history.json',h);put(folder/'report.json',m)
            for n,v in [('latest.json',j),('paper-history.json',h),('month-shadow-data.json',m)]:put(src/n,v)
            (src/'private-legacy.bin').write_bytes(b'x'*29)
            r['phase']=verified(src,d);p,a=project(r,j,h)
            for n,v in [('active.json',r['phase']),('history.json',a),('public-paper.json',p)]:put(dest/n,v)
            for _ in range(2):
                refresh(folder,dist,datetime.fromisoformat(j['generated_at']));check(dest,dist)
                self.assertEqual(read(dist/'paper-history-legacy.json'),h)
                self.assertEqual(read(dist/'latest.json')['assets'],j['assets'])
            engine.assert_not_called()
