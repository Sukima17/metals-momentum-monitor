import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import datetime,timedelta
from unittest.mock import patch

from refresh_control import TZ
from tools import close_clock,close_feed,close_observe,close_batch


class CloseReliability(unittest.TestCase):
    def test_late_tail_only_missing_may_retry(self):
        time=datetime(2026,12,18,16,56,tzinfo=TZ)
        bars=[dict(datetime=(time.date()-timedelta(days=i)).isoformat(),open=9,high=11,low=8,close=10,settle=9)
              for i in reversed(range(61))]
        cfg=dict(assets=[{'symbol':s} for s in ['CU0','PB0','AL0']])
        with TemporaryDirectory() as folder, patch.dict(os.environ,CLOSE_BATCH_DIR=folder), \
             patch('momentum_monitor.fetch_sina_daily_bars',side_effect=lambda s,*a:bars[:-1] if s=='PB0' else bars), \
             patch('momentum_monitor.request_text') as get:
            def payload(x):return 'reply=('+json.dumps([[r['datetime'],9,11,8,10,90,5,r['settle']] for r in x])+');'
            get.return_value=payload([*bars[:-1],dict(bars[-1],settle=0)])
            self.assertFalse(close_clock.ready(cfg,time,tail=True))
            self.assertFalse(close_batch.cached('PB0',time))
            get.return_value=payload(bars)
            self.assertTrue(close_clock.ready(cfg,time,tail=True))
            self.assertEqual(get.call_count,2)
            self.assertTrue(all('symbol=PB0' in c.args[0] and '&_=' not in c.args[0] for c in get.call_args_list))
            self.assertTrue(close_clock.ready(cfg,time,tail=True))
            self.assertEqual(get.call_count,2)

    def test_dated_amount_must_match_contract_volume_and_prices(self):
        row=['J2701',2195.5,2196.5,2112,2116,42770,None,None,None,True,None]
        obs=[2195.5,2196.5,2112,2116,42770,9195318784]
        for x in (None,[1,*obs[1:]],[*obs[:4],50000,obs[-1]],[*obs[:5],1]):
            self.assertFalse(close_observe.fill_turnover(row,x,100,'east'))
        self.assertIsNone(row[6])
        self.assertTrue(close_observe.fill_turnover(row,obs,100,'east'))
        self.assertEqual(row[6],obs[-1])
        self.assertFalse(close_observe.fill_turnover(row,obs,100,'east'))

    def test_duplicate_dated_quote_not_accepted(self):
        line='2026-12-18,625.5,624,629,622,209718,13113449984'
        with patch.object(close_feed,'fetch',return_value={'data':{'code':'i2705','klines':[line,line]}}):
            self.assertIsNone(close_feed.east('I2705','DCE','2026-12-18'))

    def test_mismatched_volume_not_promoted_to_main(self):
        bars=[dict(date='2026-12-%02d'%i,open=19270,high=19400,low=18915,close=19025) for i in range(1,22)]
        tape={b['date']:['AL2702',19270,19400,18915,19025,334869,32145760550,None,None,False,335478,'shfe'] for b in bars}
        a=dict(daily_candles=bars,daily_close=19025,daily_date=bars[-1]['date'],multiplier=5,exchange='SHFE',symbol='AL0')
        out=close_observe.calculate(a['daily_date'],a,tape)
        self.assertIsNone(out['vwap'])
        self.assertAlmostEqual(out['contract_vwap'],32145760550/335478/5)
        tape[a['daily_date']][-1]='east'
        self.assertIsNone(close_observe.calculate(a['daily_date'],a,tape).get('contract_vwap'))
