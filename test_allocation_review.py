"""Audit evidence must follow the staged order, not the next day's indicators."""
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import momentum_monitor as m


class AllocationReviewTest(unittest.TestCase):
    def test_staged_add_and_trailing_stop(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(m, 'PAPER_PATH', Path(tmp)/'book.json'), \
                patch.object(m, 'PAPER_REPORT_PATH', Path(tmp)/'report.json'), \
                patch.object(m, 'update_individual_forced_books', return_value={}):
            config={**m.load_config(),'paper_asset_ids':['copper']}
            template=next(a for a in config['assets'] if a['id']=='copper')

            def scan(day, opening, close):
                date=f"2026-12-{day:02d}"
                row={**template, "daily_date":date, "daily_open":opening, "daily_close":close,
                     "price":close, "bar_time":date+" 15:00:00", "sim_margin_rate":0.30,
                     "risk_levels":{"entry_reference":close, "long_atr_stop":close-20, "short_atr_stop":close+20},
                     "signal":"long", "strategy_comparison":[{"key":"m","latest_target":1}],
                     "strategy_selection":{"selected":{"key":"m","name":"Test"}},
                     "volatility_control":{"position_multiplier":1},
                     "trend_quality":{"risk_adjusted_trend":1,"noise_ratio":0.2,"volatility_20d_pct":4},
                     "live_daily":{"date":date,"status":"closed","close":close,"high":max(opening,close),"low":min(opening,close)}}
                row['daily_candles']=[{'date':date,'open':opening,'close':close,'high':max(opening,close),'low':min(opening,close)}]
                row['risk_levels']['source_date']=date
                row['strategy_selection']['selected']['sample_end']=date
                row['strategy_comparison'][0]['signal_asof']=date
                row['allocation_close_inputs']={**{k:row[k] for k in ('symbol','signal','price','risk_levels','trend_quality','volatility_control','strategy_selection','strategy_comparison')},'asof':date,'hour_asof':date+' 15:00:00','factor_dates':dict.fromkeys(('technical','method','trend','volatility','stops'),date)}
                p=m.update_allocation_paper_portfolio([row],datetime.fromisoformat(date+"T16:00:00"),config,{})
                return p['positions'][0],json.loads(m.PAPER_REPORT_PATH.read_text(encoding='utf8'))

            plan,_=scan(1,100,100)
            self.assertEqual(plan['signed_lots'],0)
            self.assertGreater(plan['next_target_lots'],0)
            held,_=scan(2,95,90)
            self.assertGreater(held['next_target_lots'],held['signed_lots'])
            self.assertEqual(held['stop_price'],80)
            added,rep=scan(3,91,115)
            change=rep['position_changes'][0]
            self.assertEqual((change['signal_date'],change['price'],change['fill_basis']),('2026-12-02',91,'daily_open'))
            self.assertEqual(change['sizing_basis']['reference_price'],90)
            self.assertEqual(change['previous_sizing_basis']['reference_price'],100)
            self.assertEqual((change['from_lots'],change['to_lots']),(held['signed_lots'],held['next_target_lots']))
            self.assertEqual(change['stop_after_fill'],80)
            self.assertEqual(added['stop_price'],95)
            line=rep['stop_line_history'][0]
            self.assertEqual((line['kind'],line['previous'],line['price'],line['basis']['atr14']),('trail',80,95,10))
            self.assertAlmostEqual(added['margin_usage_pct'],added['margin_occupied_cny']/rep['strategies'][0]['equity']*100)
            waiting,_=scan(4,113,89)
            self.assertGreater(waiting['signed_lots'],0)
            self.assertEqual((waiting['next_target_lots'],waiting['next_budget_pct'],waiting['stop_exit_scheduled']),(0,0,True))
            flat,rep=scan(7,85,87)
            self.assertEqual(flat['signed_lots'],0)
            fill=rep['position_changes'][0]
            self.assertEqual((fill['stop_exit_trigger']['confirmed_close'],fill['stop_exit_trigger']['stop_price'],fill['price']),(89,95,85))
            _,again=scan(7,85,87)
            self.assertEqual(len(again['position_changes']),len(rep['position_changes']))
            self.assertEqual(len(again['stop_line_history']),len(rep['stop_line_history']))


if __name__=='__main__':
    unittest.main()
