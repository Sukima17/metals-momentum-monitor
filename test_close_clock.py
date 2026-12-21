import unittest
from unittest.mock import patch
from datetime import datetime
from tools.close_clock import decide,pace
from refresh_control import TZ

class CloseClock(unittest.TestCase):
    @patch('momentum_monitor.time.sleep')
    @patch('momentum_monitor.request_text')
    def test_minute_close_rejects_stale_or_duplicate_end_without_excess_requests(self,get,sleep):
        import momentum_monitor as m
        from json import dumps
        at=datetime(2026,12,17,16,40,tzinfo=TZ)
        def response(end):
            times=[f'2026-12-17 {10+i//12:02}:{i%12*5:02}:00' for i in range(35)]+[end]
            return 'x=('+dumps([[t,1,2,1,2,1,1] for t in times])+');'
        good,bad=response('2026-12-17 15:00:00'),response('2026-12-17 14:55:00')
        get.side_effect=[bad,TimeoutError(),good]
        bars=m.fetch_sina_minute_bars('AO0','5',close_at=at)
        self.assertEqual(get.call_count,3)
        self.assertNotIn('&_=',get.call_args_list[0].args[0])
        self.assertIn('&_=',get.call_args_list[1].args[0])
        self.assertEqual(bars[-1]['datetime'],'2026-12-17 15:00:00')
        for data in [bars[:-1],bars+[bars[-1]]]:
            with self.assertRaises(ValueError):m.require_close_minute(data,'AO0','5',at)

    @patch('tools.close_clock.ready')
    def test_read_only_rehearsal_never_publishes_and_delayed_relay_skips_sealed_close(self,check):
        from refresh_control import route
        from os import environ
        now=datetime(2026,12,17,16,40,tzinfo=TZ)
        for complete in (False,True):
            check.return_value=complete
            plan=route(now,task='check-close')
            self.assertEqual((plan['site'],plan['month']),('no','none'))
        self.assertEqual(check.call_count,2)
        with patch.dict(environ,{'FROM_CLOCK':'true'}):
            proof=dict(schema=1,expected='2026-12-17',close_complete=True,freeze_complete=True)
            self.assertEqual(route(now,proof=proof)['site'],'no')

    @patch('momentum_monitor.fetch_sina_daily_bars')
    def test_late_partial_batch_only_requests_missing_and_cannot_cross_days(self,fetch):
        from pathlib import Path
        import tempfile
        from tools.close_clock import ready
        from os import environ
        now=datetime(2026,12,17,16,40,tzinfo=TZ)
        symbols=['CU0','AL0','NI0','ZN0','PB0','LC0']
        cfg={'assets':[{'symbol':s} for s in symbols]}
        bar=dict(datetime='2026-12-17',open=3,close=4,low=2,high=5,settle=3)
        from datetime import timedelta
        def fetcher(sym,*args):
            end=now.date()-timedelta(days=int(sym=='NI0' and not released))
            return [dict(bar,datetime=(end-timedelta(days=i)).isoformat()) for i in reversed(range(60))]
        fetch.side_effect=fetcher
        with tempfile.TemporaryDirectory() as folder,patch.dict(environ,{'CLOSE_BATCH_DIR':folder}):
            released=False
            self.assertFalse(ready(cfg,now))
            self.assertEqual(fetch.call_count,6)
            fetch.reset_mock()
            released=True
            self.assertTrue(ready(cfg,now))
            self.assertEqual([a.args[0] for a in fetch.call_args_list],['NI0'])
            fetch.reset_mock()
            self.assertTrue(ready(cfg,now))
            fetch.assert_not_called()
            from tools.close_batch import digest,cached
            saved=digest(cfg,now)
            self.assertEqual(len(saved),64)
            from tools.close_batch import check_snapshot
            rows=[dict(symbol=s,daily_date='2026-12-17',daily_open=3,daily_high=5,daily_low=2,daily_close=4,daily_settle=3) for s in symbols]
            check_snapshot(rows,cfg,now)
            rows[2]['daily_close']=3
            with self.assertRaisesRegex(ValueError,'NI0'):check_snapshot(rows,cfg,now)
            self.assertIsNone(cached('NI0',now-timedelta(minutes=2)))
            self.assertIsNone(cached('NI0',now.replace(hour=21)))
            (Path(folder)/'2026-12-17'/'NI0.json').write_bytes(b'{')
            self.assertFalse(digest(cfg,now))
            self.assertTrue(ready(cfg,now))
            self.assertEqual([a.args[0] for a in fetch.call_args_list],['NI0'])
            self.assertEqual(digest(cfg,now),saved)
            self.assertFalse(ready(cfg,now+timedelta(days=1)))

    def test_oi_independent_of_failed_child_marks(self):
        from refresh_control import route
        d='2026-12-16'
        r=dict(schema=1,expected=d,market_day=d,book_day=d,freeze_status='frozen',
               close_complete=False,freeze_complete=False,account_receipt=dict(marked=21,accounts=23),
               research={'research_complete':True,'source_gaps':{'品种总持仓':['copper']},
                         'modules':{'择优组合＋逐品种账户':{'missing':['overview_method_v1']}}})
        for hour,minute,slot,cron in [(18,23,'primary','23 10 * * 1-5'),(20,20,'retry','20 12 * * 1-5')]:
            now=datetime(2026,12,16,hour,minute,tzinfo=TZ)
            self.assertEqual(decide(now,r,False),'oi-only')
            self.assertEqual(route(now,cron,proof=r).get('lane'),'oi')
            self.assertEqual(route(now,task='auto',proof=r).get('lane'),'oi')
            self.assertEqual(decide(now,dict(r,book_day='2026-12-15'),True),'auto')
            r.update(oi_attempt_slot=slot,oi_attempt_day=d)
            self.assertEqual(route(now,task='oi-only',proof=r)['site'],'no')
            self.assertEqual(decide(now,r,True),'account-review')
        self.assertEqual(decide(now,dict(r,book_day='2026-12-15'),True),'auto')

    @patch('momentum_monitor.fetch_sina_daily_bars')
    def test_late_settlement_reports_all_missing_symbols(self,fetch):
        from tools.close_clock import ready
        from contextlib import redirect_stdout
        import io
        stamp=datetime(2026,12,15,16,10,tzinfo=TZ)
        cfg={'assets':[{'symbol':s} for s in ['CU0','AL0','PB0','ZN0','NI0','LC0','SN0','AO0']]}
        def provider(symbol,*args,**kwargs):
            if symbol=='PB0':raise TimeoutError()
            return [dict(datetime='2026-12-15',open=2,low=1,high=3,close=2,settle=0 if symbol=='AL0' else 2)]
        fetch.side_effect=provider
        output=io.StringIO()
        with redirect_stdout(output):
            self.assertFalse(ready(cfg,stamp))
        self.assertIn('AL0 结算价待核',output.getvalue())
        self.assertIn('PB0 接口超时',output.getvalue())
        self.assertEqual(fetch.call_count,len(cfg['assets']))

    def test_same_day_daily_display_is_not_proof_of_usable_settlement(self):
        from tools.close_clock import daily_verified
        stamp=datetime(2026,12,11,16,50,tzinfo=TZ)
        receipt=dict(expected='2026-12-11',market_day='2026-12-11',book_day='2026-12-10',
            research={'modules':{'确认日K与品种研究':{'ready':20,'missing':[]}}})
        self.assertFalse(daily_verified(receipt,stamp,20))
        receipt.update(book_day='2026-12-11')
        self.assertTrue(daily_verified(receipt,stamp,20))

    @patch('momentum_monitor.fetch_sina_daily_bars')
    def test_wait_for_all_dated_bars_without_scanning_every_symbol_early(self,fetch):
        from tools.close_clock import ready
        t=datetime(2026,12,15,15,14,tzinfo=TZ)
        cfg={'assets':[{'symbol':'CU0'},{'symbol':'NI0'}]}
        bar=dict(datetime='2026-12-15',open=3,close=4,low=2,high=5,settle=3)
        fetch.return_value=[dict(bar,datetime='2026-12-14')]
        self.assertFalse(ready(cfg,t));self.assertEqual(fetch.call_count,1)
        for partial in ([],[bar,bar],[dict(bar,settle=0)],[dict(bar,high=3)]):
            fetch.side_effect=[[bar],partial]
            self.assertFalse(ready(cfg,t))
        fetch.side_effect=[[bar],[bar]]
        self.assertTrue(ready(cfg,t))

    @patch('tools.close_clock.runs')
    def test_late_source_warns_without_repeating_every_tick(self,rs):
        from tools.close_clock import late_source
        stamp=datetime(2026,12,15,20,21,tzinfo=TZ)
        self.assertFalse(late_source(stamp.replace(hour=15),'await-source'))
        self.assertFalse(late_source(stamp,'sealed'))
        rs.assert_not_called()
        rs.return_value=[dict(conclusion='failure',updated_at='2026-12-14T12:21:00Z')]
        self.assertTrue(late_source(stamp,'await-source'))
        rs.return_value.append(dict(conclusion='failure',updated_at='2026-12-15T12:21:00Z'))
        self.assertFalse(late_source(stamp.replace(minute=35),'await-source'))

    def test_only_price_batch_recovers_old_breadth_even_if_symbol_quotes_look_fresh(self):
        from tools.close_clock import breadth_due
        t=datetime(2026,12,14,23,10,tzinfo=TZ)
        self.assertTrue(breadth_due({'last_quote':'2026-12-11 15:15:00','generated_at':t.isoformat()},t))
        self.assertFalse(breadth_due({'last_quote':'2026-12-14 230500','generated_at':t.isoformat()},t))
    def test_ready_bars_promote_unmarked_account_without_waiting_for_oi(self):
        stamp=datetime(2026,12,14,17,13,tzinfo=TZ)
        receipt={'expected':'2026-12-14','market_day':'2026-12-11','book_day':'2026-12-11',
                 'freeze_complete':False,'research':{'research_complete':False}}
        self.assertEqual(decide(stamp,receipt,True),'auto')
        self.assertEqual(decide(stamp,receipt,False),'await-source')
    def test_night_does_not_retry_missed_targets_when_account_is_current(self):
        stamp=datetime(2026,12,14,22,50,tzinfo=TZ)
        r={'expected':'2026-12-14','market_day':'2026-12-14','book_day':'2026-12-14',
           'freeze_complete':False,'research':{'research_complete':True}}
        self.assertEqual(decide(stamp,r,True),'marked-deadline-passed')
        self.assertEqual(decide(stamp,dict(r,book_day='2026-12-11'),True),'auto')
        self.assertEqual(pace(stamp),'12m')
