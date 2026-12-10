import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
import month_cloud as cloud
import refresh_control as rc
from tools.merge_open_spool import merge

def local(t): return datetime.fromisoformat(t).replace(tzinfo=cloud.TZ)

class Capture(unittest.TestCase):
    def test_real_dec9_miss_must_be_red(self):
        with self.assertRaisesRegex(RuntimeError,'开盘窗口'):
            cloud.collect_open(local('2026-12-09T19:57'),9)

    def test_empty_or_partial_is_not_success(self):
        with tempfile.TemporaryDirectory() as d, patch.object(cloud,'ROOT',Path(d)), patch.object(cloud,'sleep'), patch.object(cloud,'ASSETS',{'CU':{},'AL':{}}), patch.object(cloud,'capture',return_value=0):
            with self.assertRaisesRegex(RuntimeError,'取证'):
                cloud.collect_open(local('2026-12-09T09:00'),9)

    def test_checked_calendar_holiday_is_not_missed_open(self):
        with patch.object(cloud,'capture',side_effect=AssertionError):
            cloud.collect_open(local('2026-10-01T08:40'),9)
        with patch.object(cloud,'session_next',return_value=None), self.assertRaisesRegex(RuntimeError,'交易日'):
            cloud.collect_open(local('2026-12-31T08:40'),9)

class Refresh(unittest.TestCase):
    def test_receipt_needs_each_product_account_and_same_snapshot(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td); day='2026-12-09'; stamp=day+'T17:00:00+08:00'
            cfg=json.loads((Path(rc.__file__).parent/'config.json').read_bytes())
            def put(n,v):(p/n).write_text(json.dumps(v),encoding='utf8')
            assets=[dict(a,daily_date=day) for a in cfg['assets']]
            roots=[a['symbol'][:-1] for a in assets]
            m=dict(generated_at=stamp,assets=assets,paper_trading=dict(updated_at=stamp,positions=[]))
            h=dict(updated_at=stamp,portfolio_book={'last_day':day},individual_books={r:{'last_day':day} for r in roots})
            rows={a['id']:dict(date=day,action='observed',main={'votes':[1]*4},official={'date':day},month={'votes':[1]*4}) for a in assets}
            o=dict(snapshot=stamp,rows=rows)
            report=dict(asof=day,seals=[[day,stamp]],evidence={day:{r:dict(observed_at=stamp,sha256='a'*64) for r in roots}})
            def run():
                for n,v in [('latest.json',m),('paper-history.json',h),('overview-close.json',o),('report.json',report),('month-shadow-data.json',report)]:put(n,v)
                return rc.status(p,p,day,'local')
            self.assertTrue(run()['close_complete'])
            del report['evidence'][day]['CU'];self.assertFalse(run()['close_complete'])
            report['evidence'][day]['CU']=report['evidence'][day]['AL']
            h['individual_books']['NI']['last_day']='2026-12-08';self.assertFalse(run()['close_complete'])
            h['individual_books']['NI']['last_day']=day;o['snapshot']='older';self.assertFalse(run()['close_complete'])

    def test_target_day_for_last_close_and_holiday(self):
        self.assertEqual(rc.expected_close(local('2026-12-10T06:27')),'2026-12-09')
        self.assertEqual(rc.expected_close(local('2026-12-14T09:01')),'2026-12-11')
        self.assertEqual(rc.expected_close(local('2026-10-07T15:30')),'2026-09-30')
        with self.assertRaises(ValueError):rc.expected_close(local('2027-01-06T18:00'))

    def test_all_five_conditional_retries(self):
        self.assertEqual(len(rc.CLOSE_SLOTS),5)
        for slot in rc.CLOSE_SLOTS:
            minute,hour,*_=slot.split();t=local(f'2026-12-09T{int(hour)+8:02}:{minute}')
            fail=rc.route(t,slot,proof={})
            self.assertEqual((fail['month'],fail['site']),('close','yes'))
            good={'schema':1,'expected':'2026-12-09','close_complete':True}
            self.assertEqual(rc.route(t,slot,proof=good)['site'],'no')
            self.assertEqual(rc.route(t,slot,proof=dict(good,expected='2026-12-08'))['site'],'yes')
            self.assertEqual(rc.route(t,slot,proof=dict(good,close_complete=False))['month'],'close')
            self.assertEqual(rc.route(t,'',proof=good)['site'],'yes') # explicit refresh

    def test_delayed_overnight_refresh_cannot_reseal_yesterday(self):
        p=rc.route(local('2026-12-10T06:27'),'17 7 * * 1-5')
        self.assertEqual((p['day'],p['site'],p['month']),('2026-12-09','yes','none'))
        self.assertEqual(rc.route(local('2026-12-09T19:57'),'38 0 * * 1-5')['site'],'no')

    def test_partial_and_idempotent_opening_spool(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td); f=p/'src/2026-12-09/CU-202612090900.json'; f.parent.mkdir(parents=True)
            q=dict(event='session_open',trade_date='2026-12-09',contract='CU2702',timestamp='2026-12-09T09:00:01+08:00',
                   observed_at='2026-12-09T09:00:03+08:00',bid=10,ask=11,bid_qty=3,ask_qty=2)
            def put(q):f.write_text(json.dumps({'quotes':[q]}),encoding='utf8')
            def sync():return merge(p/'src',p/'dest','2026-12-09','open-day')
            put(q);self.assertEqual(sync(),1);self.assertEqual(sync(),1)
            put(dict(q,bid=9))
            with self.assertRaisesRegex(ValueError,'conflicting'):sync()
            put(dict(q,observed_at='2026-12-09T19:57:00+08:00'))
            with self.assertRaisesRegex(ValueError,'late'):sync()
            legs=rc.opening_coverage(p,'2026-12-09',[{'symbol':'CU0'},{'symbol':'LC0'}])
            self.assertEqual(legs['夜盘'],['CU'])
            self.assertEqual(legs['日盘'],['CU','LC'])

    def test_one_scheduled_entry_and_no_duplicate_scan(self):
        files=list((Path(__file__).parent/'.github/workflows').glob('*.yml'))
        self.assertEqual(sorted(p.name for p in files if '\n  schedule:' in p.read_text(encoding='utf8')),['pages.yml'])
        self.assertEqual(sum(p.read_text(encoding='utf8').count('python momentum_monitor.py --scan') for p in files),1)
        s=next(p for p in files if p.name=='pages.yml').read_text(encoding='utf8')
        for cron in rc.CLOSE_SLOTS|set(rc.OPENS):
            self.assertEqual(s.count('cron: "'+cron+'"'),1)
        self.assertIn('needs: [route, evidence]',s)
        self.assertIn('refresh_control.py verify-live',s)
