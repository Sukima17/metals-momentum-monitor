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
