from copy import deepcopy
import unittest
from month_books import book,freeze,step
from test_month_shadow import S,bar,depth
from paper_statement import product_pnl
from official_paper import legs
from carry_handoff import attach, inventory,stated_month,close_marks

D='2026-12-08'; N='2026-12-09'
def position(q=-2,month=None):
    return {'qty':q,'month':month,'mark':1000.,'stop':1200.,'entry':1050.,'entry_time':D,
            'basis_field':'daily_close','carry_date':D,'symbol':'CU0'}
def start(month=None):
    b=book(100000);step(b,D,{},{})
    attach(b,{'CU':position(month=month)},D,100000)
    return b
class Carry(unittest.TestCase):
    def test_no_double_open_or_unknown_old_leg_even_with_full_new_quote(self):
        b=start();freeze(b,'CU',D,'CU2709',-2,'原冻结目标',10)
        q=depth('CU2709',1400,N)
        step(b,N,{'CU':{'CU2709':bar(1400)}},S,{q['timestamp']:{'CU2709':q}},
             carry_marks={'CU':{'daily_close':1010.,'day':N,'symbol':'CU0','source_time':N+'T16:00:00+08:00'}})
        self.assertFalse(b['fills']);self.assertEqual(b['positions']['CU']['qty'],-2);self.assertIn('CU',b['pending'])
        self.assertEqual(b['equity'],100000);self.assertIsNone(b['curve'][-1]['equity'])
        self.assertEqual(b['curve'][-1]['provisional_equity'],99900)
        self.assertEqual(b['waits'][-1]['status'],'旧仓月份待核');self.assertEqual(legs(b)[1]['CU'][0],1050.)
        snapshot=deepcopy(b);step(b,N,{},S);self.assertEqual(b,snapshot)
    def test_verified_inherited_position_roll_only_once_and_no_basis_jump(self):
        b=start('CU2705');freeze(b,'CU',D,'CU2709',-2,'换月',10)
        quotes={s:depth(s,px,N) for s,px in [('CU2705',1000),('CU2709',1400)]}
        qs={quotes['CU2705']['timestamp']:quotes}
        step(b,N,{'CU':{'CU2705':bar(1000),'CU2709':bar(1400)}},S,qs)
        self.assertEqual(len(b['rolls']),1);self.assertEqual(len(b['fills']),2)
        self.assertAlmostEqual(b['equity']-100000,-sum(x['fee']+x['slippage']+x['half_spread_cost'] for x in b['fills']))
        self.assertAlmostEqual(product_pnl(b,'CU',5),b['equity']-100000)
        self.assertEqual([(e['from_lots'],e['to_lots']) for e in legs(b)[0]],[(-2,0),(0,-2)])
    def test_missing_legacy_price_is_unknown_not_zero(self):
        b=start();step(b,N,{},S);self.assertIsNone(b['curve'][-1]['provisional_equity'])
    def test_old_settlement_not_close_and_no_future_snapshot(self):
        b=book(100000);step(b,D,{},{});i=dict(position(),basis_field='daily_settle');attach(b,{'CU':i},D,100000)
        a=dict(symbol='CU0',daily_close=1030,daily_settle=1010,daily_date=N)
        snap=dict(generated_at=N+'T15:30:00+08:00',assets=[a])
        self.assertFalse(close_marks(dict(snap,generated_at='2026-12-10T15:30:00+08:00'),N))
        step(b,N,{},S,carry_marks=close_marks(snap,N));self.assertEqual(b['curve'][-1]['provisional_equity'],99900)
        self.assertIsNone(b['curve'][-1]['equity']);self.assertEqual(b['equity'],100000)
    def test_evidence_is_account_dated_and_specific_not_strategy_target(self):
        x=dict(symbol='CU0',contract='CU2705',frozen_plan={'contract':'CU2705'})
        at=D+'T16:00:00+08:00';args=(x,'portfolio',D,-2,1000,at)
        self.assertIsNone(stated_month(*args))
        x['contract_evidence']=dict(type='account_position_statement',account='portfolio',document_id='test-receipt',
            contract='CU2705',date=D,raw_mark=1000,signed_lots=-2,recorded_at=at)
        self.assertEqual(stated_month(*args),'CU2705')
        x['contract_evidence']['account']='CU';self.assertIsNone(stated_month(*args))
    def test_unmapped_close_stop_waits_for_leg_never_uses_proxy_fill(self):
        b=start();q=depth('CU2705',1250,N);snap=dict(generated_at=N+'T16:00:00+08:00',
            assets=[dict(symbol='CU0',daily_close=1250,daily_date=N)])
        step(b,N,{},S,{q['timestamp']:{'CU2705':q}},carry_marks=close_marks(snap,N));self.assertTrue(b['pending']['CU']['stop_exit'])
        self.assertFalse(b['fills']);self.assertEqual(b['positions']['CU']['qty'],-2);self.assertTrue(b['stops'][0]['carry_stop'])
    def test_late_or_repeat_correction_does_not_duplicate(self):
        b=start();before=deepcopy(b);attach(b,{'CU':position()},D,100000);self.assertEqual(before,b)
        with self.assertRaises(ValueError):attach(b,{'CU':position(-3)},D,100000)
        b['fills'].append({'test':True})
        with self.assertRaises(ValueError):attach(b,{'CU':position()},D,100000)
