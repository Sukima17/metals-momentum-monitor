import unittest
from tools.decision_receipt import coverage
class Evidence(unittest.TestCase):
    def test_yesterday_held_position_is_not_a_same_day_opportunity(self):
        d='2026-12-14';asset=dict(id='copper',daily_date=d,daily_close=12,daily_candles=[{'date':d,'close':12}],risk_levels={'source_date':d})
        own={'asset_id':'copper','confirmed_date':d,'signed_lots':0,'frozen_plan':None}
        pos={'asset_id':'copper','signed_lots':0,'frozen_plan':None}
        book={'book_day':d,'positions':[pos],'individual_forced':{'accounts':[own]}}
        m={'generated_at':d+'T16:05:00+08:00','assets':[asset],'paper_trading':book}
        ov={'snapshot':m['generated_at'],'rows':{'copper':{'date':d,'action':'观望','main':{'date':d,'votes':[0,0,0,0]}}}}
        cfg={'assets':[{'id':'copper'}],'paper_asset_ids':['copper']}
        self.assertEqual(coverage(m,book,ov,d,cfg)['opportunity_ready'],1)
        self.assertEqual(coverage(m,dict(book,book_day='2026-12-11'),ov,d,cfg)['opportunity_ready'],0)
