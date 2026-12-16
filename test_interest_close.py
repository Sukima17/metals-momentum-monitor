import json
import unittest
from datetime import date,timedelta
from tools.interest_close import contracts,from_style,from_tables


class ClosingInterest(unittest.TestCase):
    days=[(date(2026,11,26)+timedelta(days=i)).isoformat() for i in range(21)]
    def test_confirmed_weighted_daily_only(self):
        rows=[[d,100+i] for i,d in enumerate(self.days)]
        rec=dict(code='cufi',rows=rows)
        self.assertAlmostEqual(from_style('CU0',self.days,rec)['month'],20)
        for invalid in [dict(rec,code='alfi'),dict(rec,rows=rows[:-1]),dict(rec,rows=rows+rows[-1:]),dict(rec,rows=rows[:15]+rows[16:])]:
            self.assertIsNone(from_style('CU0',self.days,invalid))

    def test_months_may_change_but_totals_must_reconcile(self):
        tables={d:{'CU2601':10,'CU2701':90} for d in self.days}
        tables[self.days[-1]]={'CU2701':90,'CU2702':20}
        self.assertAlmostEqual(from_tables('CU0',self.days,tables)['week'],10)
        day=self.days[-1]
        def parse(rows,d='20261216'):
            return contracts('SHFE',day,json.dumps(dict(report_date=d,o_curinstrument=[
                dict(PRODUCTID='cu_f',DELIVERYMONTH=k,OPENINTEREST=v) for k,v in rows])).encode())
        rows=[('2701',90),('2702',20),('小计',110)]
        self.assertEqual(parse(rows)['CU0'],tables[day])
        for bad in [rows[:-1],rows[1:],rows+[rows[0]],rows+[rows[-1]]]:
            self.assertFalse(parse(bad).get('CU0'))
        with self.assertRaises(ValueError):parse(rows,'20261215')
