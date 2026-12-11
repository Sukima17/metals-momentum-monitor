import unittest
from datetime import datetime
from tools.check_close_retries import classify,TZ
from tools.publish_research import latest

class ResearchRelease(unittest.TestCase):
    def test_cffex_quote_uses_observation_date_and_previous_settle_not_ask(self):
        from unittest.mock import patch
        import market_universe as mu
        fields=['0']*40
        for i,v in {3:'3938',4:'22459',6:'114036',13:'4006.6',14:'4008',26:'3938.6',36:'2026-12-11',37:'10:15:58',38:'600'}.items():fields[i]=v
        raw='var hq_str_nf_IF0="'+','.join(fields)+'";'
        with patch.object(mu,'UNIVERSE',[('IF0','沪深300','CFFEX','financial')]),patch.object(mu,'_request',return_value=raw):
            b=mu.fetch_market_breadth(datetime(2026,12,11,10,16,tzinfo=TZ))
        self.assertEqual((b['last_quote'],b['down'],b['top_losers'][0]['previous_settlement']),('2026-12-11 10:15:58',1,4008))
    def test_same_day_oi_evidence_cannot_be_borrowed_from_another_date_or_product(self):
        from momentum_monitor import recovered_weighted_oi
        now=datetime(2026,12,11,9,30,tzinfo=TZ)
        for i,sym in [('alumina','AO0'),('palladium','PD0'),('hot_rolled_coil','HC0')]:
            self.assertEqual(recovered_weighted_oi(i,sym,'2026-12-10',now)['as_of'],'2026-12-10')
            self.assertIsNone(recovered_weighted_oi(i,sym,'2026-12-09',now))
            self.assertIsNone(recovered_weighted_oi(i,'CU0','2026-12-10',now))
            self.assertIsNone(recovered_weighted_oi(i,sym,'2026-12-10',datetime(2026,12,10,19,0,tzinfo=TZ)))
    def test_watchdog_only_retries_incomplete_research_not_a_stale_account(self):
        from tools.check_close_retries import repair_decision
        d='2026-12-10'; now=datetime(2026,12,10,18,30,tzinfo=TZ)
        doc={'expected':d,'book_day':'2026-12-09','research':{'expected':d,'research_complete':True,'source_gaps':{}}}
        self.assertEqual(repair_decision(now,doc,[]),'fresh')
        doc['research']['source_gaps']={'OI':['copper']}
        self.assertEqual(repair_decision(now,doc,[]),'dispatch')
        r={'status':'completed','event':'workflow_dispatch','display_title':'只读研究补刷','created_at':d+'T18:00:00+08:00'}
        for rows,expected in [([r],'backoff'),([r,r],'limit'),([dict(r,status='queued')],'running')]:
            self.assertEqual(repair_decision(now,doc,rows),expected)
        self.assertEqual(repair_decision(now,{},[]),'unverified')
    def test_replay_uses_exact_packet_not_order_or_last_holding(self):
        import gzip,json
        from pathlib import Path
        from overview_tickets import replay_tickets
        root=Path(__file__).parent
        m=json.loads(gzip.decompress((root/'data/continuous-seed-20261209.json.gz').read_bytes()))
        cfg=json.loads((root/'config.json').read_bytes())
        m['paper_trading']={'phase':'continuous_main','positions':[]}
        z=replay_tickets(m,cfg)
        self.assertEqual(set(z),set(cfg['paper_asset_ids']))
        self.assertEqual(z['copper'],dict(date='2026-12-09',source='close_replay',votes={'technical':-1,'trend':-1,'method':-1}))
        next(x for x in m['assets'] if x['id']=='copper')['allocation_close_inputs']['factor_dates']['trend']='2026-12-08'
        self.assertNotIn('copper',replay_tickets(m,cfg))
        m['paper_trading']['phase']='delivery_month'
        self.assertEqual(replay_tickets(m,cfg),{})
    def test_late_scheduler_and_manual_runs(self):
        now=datetime(2026,12,10,16,5,tzinfo=TZ)
        row=dict(display_title='定时刷新 [6 7 * * 1-5]',created_at='2026-12-10T07:38:00+00:00',run_started_at='2026-12-10T07:39:00+00:00',event='schedule',status='completed')
        self.assertEqual(classify(now,[]),(['15:06'],[]))
        self.assertEqual(classify(now,[dict(row,event='workflow_dispatch'),dict(row,status='queued')]),(['15:06'],[]))
        self.assertEqual(classify(now,[row]),([],['15:06']))
        self.assertEqual(classify(datetime(2026,12,12,21,tzinfo=TZ),[]),([],[]))
    def test_unknown_not_zero(self):
        self.assertEqual(latest(dict(history=[dict(date='2026-12-09',close=10,net=0),dict(date='2026-12-10',close=11,net=None)])),'2026-12-09')
