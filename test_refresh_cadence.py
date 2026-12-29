import tempfile,unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
import momentum_monitor as m
from refresh_control import route,TZ
from refresh_cadence import quote_window
from intraday_prices import trade_day,bar_quote
from tools.check_close_retries import repair_decision

def t(x):return datetime.fromisoformat(x).replace(tzinfo=TZ)
class Cadence(unittest.TestCase):
    def test_market_clock(self):
        for day in ('2026-12-11T14:15','2026-12-11T21:15','2026-12-12T02:15'):
            self.assertTrue(quote_window(t(day)))
        for day in ('2026-12-11T12:00','2026-12-11T10:20','2026-12-11T18:23','2026-12-12T09:15','2026-12-14T01:00','2026-09-30T21:15'):
            self.assertFalse(quote_window(t(day)))
        self.assertEqual(trade_day(t('2026-12-12T02:15')),'2026-12-14')

    def test_one_late_retry_only_for_vendor_failure(self):
        day='2026-12-11';a=dict(id='sandbox',symbol='XX0')
        now=lambda h:t(day+'T'+h)
        with tempfile.TemporaryDirectory() as td,patch.object(m,'STATE_DIR',Path(td)),patch.object(m,'cached_position_changes',return_value=None),patch.object(m,'recovered_weighted_oi',return_value=None),patch.object(m,'fetch_eastmoney_weighted_oi',side_effect=ValueError('late')) as w,patch.object(m,'aggregate_open_interest_changes',side_effect=ValueError('unverified')) as agg,patch.dict('os.environ',{'GITHUB_ACTIONS':'true','DAILY_OI_CLAIM':day}):
            for stamp in ('10:15','15:06','15:47'):
                self.assertIsNone(m.daily_position_sample(a,day,now(stamp))['week'])
            self.assertEqual(w.call_count,0)
            for stamp in ('18:23','18:24','20:20','20:35'):
                self.assertIsNone(m.daily_position_sample(a,day,now(stamp))['as_of'])
            self.assertEqual((w.call_count,agg.call_count),(2,2))
    def test_completed_aggregate_never_fetches(self):
        a={'symbol':'XX0','id':'sandbox'};d='2026-12-11'
        with patch.object(m,'cached_position_changes',return_value=dict(mode='aggregate_all_contracts',as_of=d,day=0,week=1,month=2,constituents=[{'as_of':d}])),patch.object(m,'fetch_eastmoney_weighted_oi') as w:
            self.assertEqual(m.daily_position_sample(a,d,t(d+'T18:23'))['as_of'],d);w.assert_not_called()
    def test_oi_gap_not_a_price_retry(self):
        day='2026-12-11';p=dict(schema=1,expected=day,market_day=day,close_complete=True,freeze_status='frozen',research=dict(expected=day,research_complete=True,source_gaps={'品种总持仓':['nickel']}))
        for hm,slot,expected in [('15:47','47 7 * * 1-5','no'),('18:23','23 10 * * 1-5','yes')]:
            self.assertEqual(route(t(day+'T'+hm),slot,proof=p)['site'],expected)
        p['oi_attempt_day']=day
        p['oi_attempt_slot']='primary'
        self.assertEqual(route(t(day+'T20:20'),'20 12 * * 1-5',proof=p)['lane'],'oi')
        p['oi_attempt_slot']='retry'
        self.assertEqual(route(t(day+'T20:20'),'20 12 * * 1-5',proof=p)['site'],'no')
        self.assertNotEqual(repair_decision(t(day+'T20:55'),p,[]),'dispatch')
        p['freeze_status']='no_frozen_target'
        p['book_day']=day
        p['research']['modules']={'确认日K与品种研究':dict(ready=20,missing=[])}
        self.assertEqual(route(t(day+'T20:20'),'20 12 * * 1-5',proof=p)['site'],'yes')


class HolidayMinutes(unittest.TestCase):
    prev, day = '2026-12-31', '2027-01-04'

    @staticmethod
    def day_ends(day):
        # Independent of expected_ends: three day sessions, END stamps only.
        from datetime import timedelta
        return {(datetime.fromisoformat(day+' '+start)+timedelta(minutes=5*i)).isoformat(sep=' ')
                for start, count in [('09:00',15), ('10:30',12), ('13:30',18)]
                for i in range(1,count+1)}

    def test_reopenings_have_day_bars_only(self):
        from move_watch import expected_ends
        for prev, day in [(self.prev,self.day), ('2027-02-04','2027-02-15'),
                          ('2027-04-02','2027-04-06'), ('2027-04-30','2027-05-06'),
                          ('2027-06-08','2027-06-10'), ('2027-09-14','2027-09-16'),
                          ('2027-09-30','2027-10-08')]:
            for root in ('CU','AG','RB','I','LC','SF','SM','PT','PD'):
                with self.subTest(day=day, root=root):
                    self.assertSetEqual(expected_ends(prev,day,root), self.day_ends(day))
        self.assertFalse(expected_ends(self.prev,self.day,'UNKNOWN'))

    def test_reject_false_adjacency(self):
        from move_watch import expected_ends
        for prev, day in [(self.prev,'2027-01-01'), ('2027-01-01',self.day),
                          (self.day,'2027-01-07'), (self.day,'2027-01-08'),
                          ('2027-01-08','2027-01-09'), ('2027-12-31','2028-01-03')]:
            self.assertFalse(expected_ends(prev,day,'CU'), (prev,day))

    def test_resumed_night_and_normal_weekend(self):
        from move_watch import expected_ends
        for prev, day, midnight in [('2026-12-30',self.prev,self.prev),
                                    (self.day,'2027-01-05','2027-01-05'),
                                    ('2027-01-08','2027-01-11','2027-01-09')]:
            for root, count in [('AU',111), ('NI',93), ('JM',69), ('LC',45)]:
                ends = expected_ends(prev,day,root)
                self.assertEqual(len(ends),count)
                self.assertEqual(prev+' 21:05:00' in ends,count>45)
                self.assertEqual(midnight+' 00:05:00' in ends,count>69)

    def test_first_hit_requires_complete_matching_session(self):
        from move_watch import excursion, forming_move
        from test_move_watch import bar
        prev, last = bar(self.prev), bar(self.day,h=106)
        rows = [bar(s) for s in sorted(self.day_ends(self.day))]
        rows[0]['high'] = 106
        noise = [bar(self.prev+' 21:05:00',h=120),bar(self.day+' 21:05:00',h=120)]
        move = excursion(prev,last,rows+noise,'CU')
        self.assertTrue(move['time_verified'])
        self.assertEqual(move['first']['上'],'01-04 09:00–09:05（5分钟）')
        for bad in (rows[:-1], rows+rows[:1], rows[1:]+[dict(rows[0],high=107)]):
            self.assertFalse(excursion(prev,last,bad,'CU')['time_verified'])
        live = forming_move(prev,rows+noise,self.day,'CU',self.day+' 09:05:00')
        self.assertTrue(live['provisional'] and live['active'])
        self.assertFalse(live['time_verified'])
        self.assertEqual(live['high'],106)

    def test_reopening_quote_and_staged_close(self):
        from tools.staged_overview import choose
        from test_move_watch import bar
        now = t(self.day+'T15:06')
        history = [bar(self.prev)]
        prior = dict(daily_date=self.prev,daily_candles=history)
        rows = [bar(s) for s in sorted(self.day_ends(self.day))]
        with patch('intraday_prices.daily_four_factor',return_value={'rsi':55}):
            def quote(bars):
                return bar_quote({'symbol':'CU0'},prior,{},now,lambda *_:bars)
            self.assertNotIn('live_daily',quote(rows[1:]))
            q = quote(rows)
        self.assertEqual(q['live_daily']['observations'],45)
        self.assertEqual(choose('CU0',now,history,q)[0],'provisional')


class DomesticSessions(unittest.TestCase):
    def test_local_clock_including_saturday_and_shanghai_offset(self):
        for stamp in ('2026-12-31T20:55', '2027-01-01T00:05', '2027-01-01T09:10',
                      '2027-01-04T00:05', '2027-01-09T02:36', '2028-01-04T09:10'):
            self.assertFalse(m.in_research_session(t(stamp)),stamp)
        for stamp in ('2027-01-04T08:55','2027-01-04T20:55','2027-01-09T02:35'):
            self.assertTrue(m.in_research_session(t(stamp)),stamp)
        self.assertTrue(m.in_research_session(datetime.fromisoformat('2027-01-04T01:10+00:00')))

    def test_local_close_scan_skips_holiday(self):
        with patch.object(m.time,'sleep',side_effect=[None,None,StopIteration]), \
             patch.object(m,'datetime') as clock, patch.object(m,'scan_once') as scan, \
             patch.object(m,'refresh_breadth_only') as breadth:
            clock.now.side_effect=[t('2027-01-01T15:22'),t('2027-01-04T15:22')]
            with self.assertRaises(StopIteration):
                m.scheduler_loop(900)
            scan.assert_called_once_with()
            breadth.assert_not_called()

    def test_local_aggregate_includes_saturday_extreme(self):
        from test_move_watch import bar
        a=dict(symbol='CU0',exchange='SHFE',bar_timezone='Asia/Shanghai')
        prior=[bar('2027-01-08')]
        rows=[bar('2027-01-08 21:05:00'),bar('2027-01-09 00:05:00',h=120),
              bar('2027-01-09 01:05:00',h=125),bar('2027-01-11 09:05:00')]
        live=m.build_live_daily_bar([],prior,rows,a,t('2027-01-11T09:06'))
        self.assertEqual((live['datetime'],live['observations'],live['high']),('2027-01-11',3,120))
        self.assertEqual(prior,[bar('2027-01-08')])

    def test_local_aggregate_rejects_holiday_and_day_only_nights(self):
        from test_move_watch import bar
        a=dict(symbol='CU0',exchange='SHFE',bar_timezone='Asia/Shanghai')
        prior=[bar('2026-12-31')]
        rows=[bar('2026-12-31 21:05:00',h=125),bar('2027-01-01 00:05:00',h=130)]
        closed=m.build_live_daily_bar([bar('2027-01-01')],prior,rows,a,t('2027-01-01T09:10'))
        self.assertEqual(closed['status'],'closed')
        rows += [bar('2027-01-04 09:05:00'),bar('2027-01-04 21:05:00',h=110)]
        for sym, day, high in [('CU0','2027-01-05',110),('LC0','2027-01-04',101)]:
            live=m.build_live_daily_bar([],prior,rows,dict(a,symbol=sym),t('2027-01-04T21:06'))
            self.assertEqual((live['datetime'],live['observations'],live['high']),(day,1,high))

    def test_delivery_month_hourly_session(self):
        from month_signals import trading_day
        for stamp in ('2026-12-31 22:00:00','2027-01-01 00:00:00','2027-01-01 10:00:00'):
            self.assertIsNone(trading_day(stamp,'CU2703'))
        self.assertIsNone(trading_day('2027-01-04 22:00:00','LC2703'))
        self.assertEqual(trading_day('2027-01-04T14:00:00+00:00','CU2703'),'2027-01-05')
        self.assertIsNone(trading_day('2027-01-09 02:00:00','CU2703'))
        self.assertEqual(trading_day('2027-01-09 02:00:00','AG2703'),'2027-01-11')
        self.assertEqual(trading_day('2027-01-04 22:00:00','CU2703'),'2027-01-05')
        self.assertEqual(trading_day('2027-01-04 15:00:00','SF705'),'2027-01-04')

    def test_strict_open_checks_session_before_price(self):
        from month_books import opening
        from test_month_shadow import depth
        def price(contract,stamp,day):
            quote=depth(contract,100,day)
            quote.update(timestamp=stamp+':01+08:00',observed_at=stamp+':03+08:00')
            return opening(contract,1,{}, {contract:quote},True,day)
        self.assertIsNone(price('CU2703','2026-12-31T21:00','2027-01-04'))
        self.assertIsNone(price('CU2703','2027-01-01T09:00','2027-01-01'))
        self.assertIsNone(price('LC2703','2027-01-04T21:00','2027-01-05'))
        self.assertEqual(price('LC2703','2027-01-04T09:00','2027-01-04')[0],101)
        self.assertEqual(price('CU2703','2027-01-04T21:00','2027-01-05')[0],101)
        self.assertEqual(price('CU2703','2027-01-08T21:00','2027-01-11')[0],101)

    def test_no_fetch_for_cancelled_open(self):
        from month_open_capture import capture
        with patch.object(m,'request_text') as fetch:
            self.assertEqual(capture('CU',t('2026-12-31T21:00'),'2027-01-04'),0)
            self.assertEqual(capture('LC',t('2027-01-04T21:00'),'2027-01-05'),0)
            fetch.assert_not_called()

    def test_invalid_night_cannot_fill_or_rewrite_a_closed_day(self):
        from copy import deepcopy
        from month_books import book, freeze, step
        from test_month_shadow import bar, depth, S
        day, contract = '2027-01-04', 'CU2703'
        wallet = book(1_000_000)
        freeze(wallet,'CU','2026-12-31',contract,1,'test',5)
        with_day_quote = deepcopy(wallet)
        bars = {'CU':{contract:bar(100)}}
        fake = dict(depth(contract,120,day),timestamp='2026-12-31T21:00:01+08:00',
                    observed_at='2026-12-31T21:00:02+08:00')
        slots = {fake['timestamp']:{contract:fake}}
        step(wallet,day,bars,S,slots)
        self.assertIn('CU',wallet['pending'])
        self.assertFalse(wallet['fills'])
        self.assertEqual(wallet['equity'],1_000_000)
        real = depth(contract,100,day)
        slots[real['timestamp']] = {contract:real}
        # A late quote must not reopen a processed day. A separate, fresh
        # book with both slots available can fill once at the real open.
        sealed = deepcopy(wallet)
        step(wallet,day,bars,S,slots)
        self.assertEqual(wallet,sealed)
        for _ in range(2):
            step(with_day_quote,day,bars,S,slots)
        self.assertEqual([x['quote_time'] for x in with_day_quote['fills']],[real['timestamp']])
