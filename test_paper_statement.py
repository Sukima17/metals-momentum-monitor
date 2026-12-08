import unittest
from copy import deepcopy
from month_books import book,freeze,step
from test_month_shadow import S,bar,depth
from paper_statement import linked_curve,product_pnl

class Statement(unittest.TestCase):
    def test_boundary_date_once_and_daily_return_continuity(self):
        old=[dict(date='2026-12-08',equity=1200,daily_pnl=78,costs=2,drawdown_pct=0)]
        phase=book(1200);phase['curve']=[dict(date='2026-12-08',equity=1200),dict(date='2026-12-09',equity=1100)]
        rows=linked_curve(old,phase,1000,'2026-12-08');self.assertEqual(len(rows),2)
        self.assertEqual(rows[0],old[0]);self.assertEqual(rows[1]['daily_pnl'],-100);self.assertEqual(rows[1]['cumulative_pnl'],100)
        broken=deepcopy(phase);broken['initial']=1000
        with self.assertRaises(ValueError):linked_curve(old,broken,1000,'2026-12-08')
    def test_month_roll_gap_never_becomes_profit_or_double_cost(self):
        q=2;b=book(100000);s1,s2='CU2705','CU2709'
        for sig,day,month,orders in [('2026-12-08','2026-12-09',s1,[s1]),('2026-12-09','2026-12-10',s2,[s1,s2])]:
            freeze(b,'CU',sig,month,q,'test',100)
            quotes={s:depth(s,1000 if s==s1 else 1200,day) for s in orders}
            step(b,day,{'CU':{s1:bar(1000),s2:bar(1200)}},S,{quotes[s1]['timestamp']:quotes})
        self.assertEqual(len(b['rolls']),1)
        net=product_pnl(b,'CU',5)
        self.assertAlmostEqual(net,b['equity']-b['initial'])
        self.assertAlmostEqual(net,-sum(f['fee']+f['slippage']+f['half_spread_cost'] for f in b['fills']))
