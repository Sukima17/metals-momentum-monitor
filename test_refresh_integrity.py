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
    def test_deploy_requires_public_receipt_for_exact_run_and_day(self):
        from unittest.mock import mock_open
        good={'schema':1,'run':'42','expected':'2026-12-09','close_complete':True}
        for doc in ({},dict(good,run='41'),dict(good,expected='2026-12-08'),dict(good,schema=0),good):
            with patch.dict(rc.os.environ,{'GITHUB_RUN_ID':'42','EXPECTED_DAY':'2026-12-09','GITHUB_OUTPUT':'mock_output'},clear=True), patch.object(rc.sys,'argv',['refresh_control','verify-live']), patch.object(rc,'live_status',return_value=doc), patch.object(rc.time,'sleep'), patch('builtins.open',mock_open()) as output:
                if doc==good:
                    rc.main();self.assertTrue(any('quality=complete' in str(c) for c in output().write.call_args_list))
                else:
                    with self.assertRaisesRegex(SystemExit,'公网未发布'):rc.main()

    def test_frozen_order_after_a_missing_day_is_booked_only_at_next_verified_open(self):
        from month_books import book,freeze,step
        from test_month_shadow import depth,bar
        for root,symbol,target in [('RB','RB2705',-76),('PT','PT2702',-1)]:
            b=book(1_000_000);freeze(b,root,'2026-12-08',symbol,target,'测试',5)
            specs={root:dict(tick=1,slip=1,multiplier=10,fee=.00012)}
            bars={root:{symbol:bar(100)}}
            step(b,'2026-12-09',bars,specs,{})
            self.assertFalse(b['fills']);self.assertIn(root,b['pending'])
            q=depth(symbol,100,'2026-12-10',100)
            for _ in range(2):step(b,'2026-12-10',bars,specs,{q['timestamp']:{symbol:q}})
            self.assertEqual([(x['signal'],x['due'],x['date'],x['change']) for x in b['fills']],
                             [('2026-12-08','2026-12-09','2026-12-10',target)])
            self.assertGreater(b['fills'][0]['fee'],0);self.assertFalse(b['pending'])

    def test_repeat_gap_can_warn_only_after_its_day_and_if_unchanged(self):
        doc=dict(schema=1,expected='2026-12-09',book_day='2026-12-08',month_day='2026-12-08',
                 market_day='2026-12-09',missing=['择优组合账本未核齐'],close_complete=False,
                 opening_missing={'日盘':['AL']},missing_book_days=['2026-12-09'],
                 sha256={'paper-history.json':'a'*64,'month-shadow-data.json':'b'*64})
        sig=rc.issue_key(doc); later=local('2026-12-10T14:10')
        self.assertEqual(rc.quality_state(doc,sig,later),'known-gap')
        self.assertEqual(rc.quality_state(doc,sig,local('2026-12-09T19:30')),'incident')
        self.assertEqual(rc.quality_state(doc,'',later),'incident')
        self.assertEqual(rc.quality_state(dict(doc,opening_missing={'日盘':['AL','CU']}),sig,later),'incident')
        self.assertEqual(rc.quality_state(dict(doc,market_day=None),sig,later),'incident')
        self.assertEqual(rc.quality_state(dict(doc,missing=[],close_complete=True,opening_missing={}),sig,later),'historical-gap')
        self.assertEqual(rc.quality_state(dict(doc,missing=[],close_complete=True,opening_missing={},missing_book_days=[]),sig,later),'complete')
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
        self.assertEqual(rc.expected_close(local('2027-01-04T09:01')),'2026-12-31')
        self.assertEqual(rc.expected_close(local('2027-02-14T18:00')),'2027-02-04')
        self.assertEqual(rc.session_next('2026-12-31'),'2027-01-04')
        self.assertEqual(rc.session_next('2027-02-04'),'2027-02-15')
        with self.assertRaises(ValueError):rc.expected_close(local('2028-01-06T18:00'))

    @patch('tools.close_clock.ready',return_value=True)
    def test_mark_without_all_next_session_targets_retries_and_surfaces_an_incident(self,_ready):
        day='2026-12-11';due='2026-12-14';at=day+'T17:46:59+08:00'
        row=dict(asset_id='copper',frozen_plan=dict(target_lots=0,signal_date=day,execution_date=due,recorded_at=at))
        paper=dict(phase='continuous_main',book_day=day,freeze_status='frozen',frozen_at=at,next_session=due,
                   positions=[row],individual_forced={'accounts':[dict(row)]})
        self.assertTrue(rc.frozen_coverage(paper,day,{'copper'},{'copper'}))
        paper['individual_forced']['accounts'][0]['frozen_plan']=None
        self.assertFalse(rc.frozen_coverage(paper,day,{'copper'},{'copper'}))
        doc=dict(schema=1,expected=day,close_complete=True,freeze_complete=False)
        self.assertEqual(rc.route(local(day+'T18:23'),'23 10 * * 1-5',proof=doc)['site'],'yes')
        self.assertEqual(rc.quality_state(doc,'',local(day+'T21:05')),'incident')

    def test_23_books_require_every_on_time_target_even_when_flat(self):
        day='2026-12-15';due='2026-12-16';at=day+'T17:46:59+08:00'
        def row():
            return dict(asset_id='cu',signed_lots=0,confirmed_date=day,
                        frozen_plan=dict(target_lots=0,signal_date=day,execution_date=due,recorded_at=at))
        def wallet():
            return dict(book_day=day,frozen_at=at,next_session=due,positions=[row()],
                        equity=100,daily_history=[dict(date=day,equity=100)])
        children={k:wallet() for k in ('overview_method_v1','overview_four_v1')}
        paper=dict(wallet(),phase='continuous_main',freeze_status='frozen',
                   individual_forced={'accounts':[row()]},selective_challengers=children)
        def ok():return rc.frozen_coverage(paper,day,{'cu'},{'cu'})
        self.assertTrue(ok())
        four=children['overview_four_v1']
        four['positions'][0]['frozen_plan']=None
        self.assertFalse(ok())
        four['positions']=[row()]
        four['positions'][0]['frozen_plan']['execution_date']=day
        self.assertFalse(ok())
        four['positions']=[row(),row()]
        self.assertFalse(ok())
        del children['overview_four_v1']
        self.assertFalse(ok())

    @patch('tools.close_clock.ready',return_value=True)
    def test_first_close_and_three_conditional_slots(self,_ready):
        self.assertEqual(len(rc.CLOSE_SLOTS),4)
        for slot in rc.CLOSE_SLOTS:
            minute,hour,*_=slot.split();t=local(f'2026-12-09T{int(hour)+8:02}:{int(minute):02}')
            fail=rc.route(t,slot,proof={})
            self.assertEqual((fail['month'],fail['site']),('close','yes'))
            good={'schema':1,'expected':'2026-12-09','close_complete':True}
            self.assertEqual(rc.route(t,slot,proof=good)['site'],'no')
            self.assertEqual(rc.route(t,slot,proof=dict(good,expected='2026-12-08'))['site'],'yes')
            self.assertEqual(rc.route(t,slot,proof=dict(good,close_complete=False))['month'],'close')
            self.assertEqual(rc.route(t,'',proof=good)['site'],'yes') # explicit refresh

    @patch('tools.close_clock.ready',return_value=False)
    def test_missing_close_never_builds_on_push_timer_or_relay(self,probe):
        t=local('2026-12-15T15:46:31')
        old=dict(expected='2026-12-15',market_day='2026-12-14',book_day='2026-12-14',freeze_complete=False)
        for slot in ('','6 7 * * 1-5','23 10 * * 1-5'):
            r=rc.route(t,slot,proof=old)
            self.assertEqual((r['site'],r['month']),('no','none'))
        self.assertEqual(probe.call_count,2) # 18:23 is not due; don't even probe
        self.assertEqual(rc.route(t,task='research-only',proof={})['site'],'no')
        probe.return_value=True
        self.assertEqual(rc.route(t,'6 7 * * 1-5',proof=old)['site'],'yes')
        self.assertEqual(rc.route(t,'23 10 * * 1-5',proof=old)['site'],'no')
        self.assertEqual(rc.route(t,'',proof=old)['site'],'yes')

    def test_delayed_overnight_refresh_cannot_reseal_yesterday(self):
        p=rc.route(local('2026-12-10T06:27'),'17 7 * * 1-5')
        self.assertEqual((p['day'],p['site'],p['month']),('2026-12-09','no','none'))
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
        self.assertEqual(sorted(p.name for p in files if '\n  schedule:' in p.read_text(encoding='utf8')),['intraday-prices.yml','pages.yml','research-pages.yml'])
        overlay=next(p for p in files if p.name=='research-pages.yml').read_text(encoding='utf8')
        self.assertIn('contents: read',overlay)
        for forbidden in ['contents: write','continuous_official.py','momentum_monitor.py --scan','git push','MONTH_VAULT_KEY',*rc.CLOSE_SLOTS,*rc.OPENS]:
            self.assertNotIn(forbidden,overlay)
        self.assertEqual(sum(p.read_text(encoding='utf8').count('python momentum_monitor.py --scan') for p in files),1)
        s=next(p for p in files if p.name=='pages.yml').read_text(encoding='utf8')
        for cron in rc.CLOSE_SLOTS:
            self.assertEqual(s.count('cron: "'+cron+'"'),1)
        self.assertIn('needs: [route, evidence]',s)
        self.assertIn('refresh_control.py verify-live',s)
