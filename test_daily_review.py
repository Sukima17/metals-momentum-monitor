import json
import unittest
from pathlib import Path
from tools.close_observe import calculate

from tools.close_feed import update
ROOT=Path(__file__).resolve().parent


class DailyReview(unittest.TestCase):
    def setUp(self):
        self.tape = json.loads((ROOT/'data/review-seed.json').read_bytes())['tape']
        self.day = '2026-12-15'

    def view(self, key, mult=5, day=None):
        d = day or self.day
        tape = self.tape[key]
        bars = [dict(date=k, open=b[1], high=b[2], low=b[3], close=b[4]) for k,b in tape.items() if k<=d]
        a = dict(symbol=key, daily_close=bars[-1]['close'], daily_date=d, daily_candles=bars, multiplier=mult)
        return calculate(d, a, tape)

    def test_jm_uses_simultaneous_opens_not_previous_close(self):
        row = self.view('JM0',60)
        self.assertLess(row['raw'],0)
        self.assertGreater(row['adj'],0)
        self.assertAlmostEqual((1+row['adj']/100)/(1+row['raw']/100),1479.5/1318)
        self.assertIn('20 日收益',row['affected'])
        self.assertNotIn('adj',self.view('JM0',60,'2026-12-14').get('why',{}))
        self.assertFalse(self.view('JM0',60,'2026-12-14')['roll'])
        self.tape['JM0'][self.day][8]=None
        self.assertIsNone(self.view('JM0',60)['adj'])

    def test_amount_volume_contract_and_close_gates(self):
        self.assertAlmostEqual(self.view('CU0')['week'],90616.70,places=2)
        self.assertIn('146945',self.view('ZN0')['why']['vwap'])
        self.assertIsNone(self.view('ZN0')['vwap'])
        self.assertIsNone(self.view('NI0',1)['week'])
        self.tape['CU0'][self.day][6]=0
        self.assertIsNone(self.view('CU0')['vwap'])

    def test_only_new_session_can_make_a_bridge(self):
        day='2026-12-16'
        rows=self.tape['CU0']
        main=[90000,90100,89900,90010,500,1000]
        old=[89110,89120,89090,89105,15,80]
        chain={'CU2701':old,'CU2702':main}
        point=update(rows,'2026-12-15',main,chain,{'CU2702':(500,225000000)})
        self.assertEqual(point[7:9],['CU2701',89110])
        self.assertIsNone(update(rows,'2026-12-15',main,{'CU2702':main},{})[8])
        self.assertIsNone(update(rows,'2026-12-15',main,dict(chain,CU2703=main),{}))
        rows[day]=point
        self.assertEqual(self.view('CU0',day=day)['vwap'],90000)


    def test_new_budget_cannot_pass_on_old_fields_or_excess_lots(self):
        from tools.review_health import budget
        basis=dict(equity=10000000,margin_per_lot=13000,budget_pct=4.2,pre_vol_budget_pct=12,
                   sizing_policy='post_cap_v1',vol_multiplier=.35)
        row=dict(signal_date='2026-12-16',execution_date='2026-12-17',target_lots=-32,sizing_basis=basis)
        self.assertTrue(budget(row,'2026-12-15','2026-12-16'))
        self.assertFalse(budget(row,'2026-12-16','2026-12-17'))
        row['target_lots']=-92
        self.assertTrue(budget(row,'2026-12-16','2026-12-17'))
        row['target_lots']=-32
        del basis['pre_vol_budget_pct']
        self.assertTrue(budget(row,'2026-12-16','2026-12-17'))


    def test_no_future_read_no_fake_fill_and_repeat_build(self):
        from tools.close_observe import assemble
        from copy import deepcopy
        rows=self.tape['CU0']
        def asset():
            return dict(symbol='CU0',exchange='SHFE',daily_candles=[
                dict(date=k,open=b[1],high=b[2],low=b[3],close=b[4]) for k,b in rows.items()],
                daily_date=max(rows),daily_close=rows[max(rows)][4],multiplier=5)
        first=assemble(self.day,[asset()],{})
        before=deepcopy(first)
        rows['2026-12-16']=['CU2701',90010,91000,89000,90200,11,None,None,None,True,None]
        later=asset()
        missing=assemble(later['daily_date'],[later],first)
        self.assertIsNone(missing['rows']['CU0']['vwap'])
        self.assertIsNone(missing['rows']['CU0']['adj'])
        self.assertEqual(before,first)
        missing['tape']['CU0']['2026-12-16']=rows['2026-12-16']
        joined=assemble(later['daily_date'],[later],missing)
        self.assertIsNone(joined['rows']['CU0']['vwap'])
        self.assertIsNotNone(joined['rows']['CU0']['adj'])
        self.assertEqual(joined,assemble(later['daily_date'],[later],joined))

    def test_old_book_and_solo_stops_are_not_counted_as_today(self):
        from tools.review_health import audit_budget
        stale=dict(asset_id='copper',signed_lots=2,stop_price=89000,confirmed_date=self.day)
        book=dict(book_day=self.day,positions=[stale],individual_forced=dict(accounts=[stale]))
        mods={}
        audit_budget(mods,book,['copper'],['copper'],'2026-12-16')
        self.assertEqual(mods['实持止损线或空仓状态']['ready'],0)
        book['book_day']='2026-12-16'
        audit_budget(mods,book,['copper'],['copper'],'2026-12-16')
        self.assertEqual(mods['实持止损线或空仓状态']['ready'],1)
        stale['confirmed_date']='2026-12-16'
        audit_budget(mods,book,['copper'],['copper'],'2026-12-16')
        self.assertEqual(mods['实持止损线或空仓状态']['ready'],2)
