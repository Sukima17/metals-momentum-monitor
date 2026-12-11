import unittest, math
from datetime import datetime
from dual_forward import allowed,method_proof,four_proof,HOME,FOUR
import momentum_monitor as m

class DualPolicy(unittest.TestCase):
    def test_common_close_excludes_legacy_fills_and_tracks_turnover_and_peak(self):
        from dual_forward import summary
        cfg={'assets':[{'symbol':'CU0','multiplier':5}]}
        base={'day':'2026-12-14','equity':12_000_000};legs=[]
        def snap(day,eq,last):
            old=dict(initial_cash=10_000_000,equity=eq,change_history=legs[:])
            children={k:dict(old,equity=10_000_000 if day==base['day'] else eq) for k in (HOME,FOUR)}
            return summary(base,old,children,day,last,cfg)
        def fill(day,l,r):return dict(execution_date=day,symbol='CU0',from_lots=l,to_lots=r,price=100_000)
        legs.append(fill(base['day'],0,4));m=snap(base['day'],base['equity'],None)
        self.assertEqual(m['original']['turnover_x'],0.)
        self.assertAlmostEqual(m['legacy_lifetime']['return_pct'],20)
        legs.append(fill('2026-12-15',4,-2));n=snap('2026-12-15',15_000_000,m)
        self.assertEqual(n['original']['turnover_x'],.25);self.assertEqual(n[HOME]['turnover_x'],.30)
        o=snap('2026-12-16',12_000_000,n);q=snap('2026-12-17',16_000_000,o)
        for k in ('original',HOME,FOUR):
            self.assertAlmostEqual(q[k]['max_drawdown_pct'],20);self.assertEqual(q[k]['first_breach'],'2026-12-16')
            self.assertEqual(o[k]['turnover_x'],n[k]['turnover_x'])
        with self.assertRaises(ValueError):snap('2026-12-21',10_000_000,q)
    def test_cutover_no_approval_or_late(self):
        self.assertFalse(allowed('2026-12-14',{}))
        cfg={'trio_forward_approved_at':'2026-12-14T21:00:01+08:00'}
        self.assertFalse(allowed('2026-12-11',cfg));self.assertFalse(allowed('2026-12-14',cfg))
        self.assertTrue(allowed('2026-12-15',cfg))
    def test_semantics(self):
        day='2026-12-14'
        self.assertEqual(method_proof(dict(key=None,method=None,side=None),day)['side'],0)
        self.assertEqual(method_proof(dict(key='ma_trend',method='MA',side=0),day)['side'],0)
        with self.assertRaises(ValueError):method_proof(dict(key='risk_adjusted_trend',method='风险调整趋势',side=-1),day)
        self.assertEqual(four_proof(dict(date=day,votes=[1,1,0,-1]),day)['side'],0)
        self.assertEqual(four_proof(dict(date=day,votes=[-1,-1,-1,1]),day)['side'],-1)
        with self.assertRaises(ValueError):four_proof(dict(date=day,votes=[1,1,1,None]),day)
    def test_scores_are_not_filtered_by_old_votes_or_divided_again(self):
        cfg=m.load_config();day='2026-12-14';listed=[a for a in cfg['assets'] if a['id'] in cfg['paper_asset_ids']][:2]
        batch=[dict(a,price=1000,trend_quality={'risk_adjusted_trend':-.7,'noise_ratio':.25,'volatility_20d_pct':v},
                    volatility_control={'position_multiplier':.8},_forward_readings={HOME:dict(day=day,label='MA',side=1),
                        FOUR:dict(day=day,label='四法',side=-1)}) for a,v in zip(listed,[4,18])]
        for model,side in ((HOME,1),(FOUR,-1)):
            rows=m.build_allocation_targets(batch,{},dict(cfg,_selective_model=model),10_000_000)
            self.assertEqual(len(rows),2)
            for r in rows:
                self.assertEqual(r['direction'],side)
                self.assertAlmostEqual(r['sizing_basis']['score'],.7*.8/1.25)
                self.assertEqual(r['sizing_basis']['conviction'],1)
