import unittest
from datetime import datetime
from unittest.mock import patch
from intraday_prices import bar_quote, TZ
from move_watch import expected_ends

DAY='2026-12-21'
PREV='2026-12-18'
NOW=datetime(2026,12,21,15,16,tzinfo=TZ)

class TestStage(unittest.TestCase):
    def test_weekend_midnight_must_be_unambiguous(self):
        stamps=expected_ends(PREV,DAY,'CU')
        sat='2026-12-19 00:00:00'
        mon=DAY+' 00:00:00'
        def quote(times):
            with patch('intraday_prices.daily_four_factor',return_value={'rsi':55}):
                return bar_quote({'symbol':'CU0'},dict(daily_date=PREV,daily_candles=[{}]),{},NOW,
                    lambda *args:[dict(datetime=t,open=10,high=12,low=9,close=11) for t in times])
        aliased=(stamps-{sat})|{mon}
        self.assertEqual(quote(aliased)['live_daily']['observations'],93)
        self.assertEqual(quote(stamps)['live_daily']['observations'],93)
        for wrong in [aliased-{'2026-12-19 00:05:00'},stamps-{sat},stamps|{mon},[*aliased,mon]]:
            self.assertNotIn('live_daily',quote(wrong))

    def test_poll_each_symbol_from_1515_only(self):
        from tools.close_clock import ready
        cfg={'assets':[{'symbol':'CU0'},{'symbol':'AL0'}]}
        with patch('momentum_monitor.fetch_sina_daily_bars',return_value=[]) as get:
            self.assertFalse(ready(cfg,NOW.replace(minute=14)))
            self.assertEqual(get.call_count,1)
            get.reset_mock()
            self.assertFalse(ready(cfg,NOW.replace(minute=15)))
            self.assertEqual(get.call_count,2)

    def test_stages_do_not_forge_a_daily_close(self):
        from tools.staged_overview import choose
        bar=dict(open=10,close=11,low=9,high=12)
        v=dict(bar,date=DAY,confirmed_date=PREV,as_of=DAY+' 15:00:00',provisional=True,
               source_mode='derived_from_real_5m',observations=93,status='close_observed')
        q=dict(price=11,bar_time=v['as_of'],live_daily=v)
        hist=[dict(bar,datetime=PREV)]
        final=dict(bar,datetime=DAY,settle=10)
        kind,bs=choose('CU0',NOW,hist,q)
        self.assertEqual(kind,'provisional')
        self.assertNotIn('settle',bs[-1])
        self.assertEqual(len(hist),1)
        self.assertEqual(choose('CU0',NOW,hist+[final],q)[0],'individual')
        self.assertEqual(choose('CU0',NOW.replace(minute=14),hist+[final],q)[0],'provisional')
        self.assertEqual(choose('CU0',NOW,hist+[dict(final,settle=0)],q)[0],'provisional')
        for change in [dict(observations=92),dict(date=PREV),dict(high=8),dict(as_of=DAY+' 14:55:00'),dict(confirmed_date='2026-12-17')]:
            self.assertFalse(choose('CU0',NOW,hist,dict(q,live_daily=dict(v,**change))))
        self.assertFalse(choose('CU0',NOW.replace(minute=4),hist,q))
        self.assertFalse(choose('CU0',NOW,hist,dict(q,price=12)))

    def test_partial_cache_advances_only_verified_rows_and_does_not_write(self):
        from tools.staged_overview import build
        cfg = {'assets':[dict(id=s, symbol=s) for s in ('CU0','AL0','PB0')]}
        first = dict(symbol='CU0', date=DAY, stage='individual')
        old = dict(symbol='AL0', date=DAY, stage='provisional')
        prev = dict(day=DAY,schema=1,rows={'CU0':first,'AL0':old})
        cache = {'bars':[dict(datetime=PREV),dict(datetime=DAY, open=2, high=2, low=1, close=2, settle=2)]}
        with patch('tools.close_batch.cached',side_effect=lambda s,t:cache if s=='AL0' else None), \
             patch('tools.close_batch.save') as write, patch('momentum_monitor.fetch_sina_daily_bars') as fetch, \
             patch('tools.staged_overview.project',return_value=dict(old,stage='individual')) as run:
            rows=build(cfg,NOW,{},prev)['rows']
        self.assertEqual(set(rows),{'CU0','AL0'})
        self.assertEqual(rows['AL0']['stage'],'individual')
        self.assertEqual(old['stage'],'provisional')
        run.assert_called_once()
        write.assert_not_called()
        fetch.assert_not_called()
