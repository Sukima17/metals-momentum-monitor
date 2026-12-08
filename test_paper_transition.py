import unittest
from copy import deepcopy
from month_data import ASSETS,CFG
from paper_transition import audit

def fixture():
    day='2026-12-08';stamp=day+'T16:00:00+08:00'
    assets=list(ASSETS.values());pool=[a for a in assets if a['id'] in CFG['paper_asset_ids']]
    accounts=[]
    for ix,a in enumerate(assets):
        equity=1000000+ix*13
        h=dict(date=day,side=-1,lots=1,completion='confirmed',equity=equity)
        accounts.append(dict(symbol=a['symbol'],equity=equity,confirmed_date=day,side=-1,signed_lots=-1,history=[h]))
    b=dict(updated_at=stamp,started_at=day,daily_history=[dict(date=day,equity=12345678)],
           positions=[dict(symbol=a['symbol'],signed_lots=-1,current_price=100,bar_time=day+' 15:00:00') for a in pool],
           mode='forward',scope=[dict(id=a['id'],name=a['name'],symbol=a['symbol']) for a in pool],initial_cash=10000000,
           history_count=0,allocation_status=dict(pending_by_symbol={}),individual_forced=dict(accounts=accounts,initial_cash_per_asset=1000000),strategies=[dict(equity=12345678,trades=0)])
    j=dict(generated_at=stamp,paper_trading=b,assets=[dict(symbol=a['symbol'],daily_date=day,daily_close=100) for a in assets])
    m=dict(asof=day,seals=[[day,stamp]],coverage={'strict':{'model':dict(ready=len(pool),required=len(pool),missing=[])}},issues={r:'已确认' for r in ASSETS})
    return j,dict(deepcopy(b),position_changes=[]),m,day

class Transition(unittest.TestCase):
    def test_distinct_capital_and_boundary_not_a_fill(self):
        j,h,m,d=fixture()
        a=audit(j,h,m,d);self.assertEqual(a['status'],'eligible');self.assertEqual(len(a['capital']),21)
        self.assertEqual(a['capital']['portfolio'],12345678);self.assertNotEqual(a['capital']['CU'],a['capital']['AU'])
        self.assertEqual((a['transition_fee'],a['transition_pnl']),(0,0))
    def test_late_and_divergent_archives(self):
        j,h,m,d=fixture();j['assets'][0]['daily_date']='2026-12-07'
        j['paper_trading']['individual_forced']['accounts'][0]['confirmed_date']='2026-12-07'
        h['updated_at']='2026-12-08T15:00:00+08:00'
        a=audit(j,h,m,d);self.assertEqual(a['status'],'blocked');self.assertGreaterEqual(len(a['issues']),3)
    def test_expired_exit_not_deleted_and_future_only_archived(self):
        j,h,m,d=fixture()
        for b in (h,j['paper_trading']):
            b['allocation_status']['pending_by_symbol']={'CU0':{'execution_date':d},'AL0':{'execution_date':'2026-12-09'}}
        a=audit(j,h,m,d);self.assertEqual(a['status'],'blocked');self.assertEqual(a['archived_future_orders'],['AL0'])
    def test_flat_confirmed_open_exit_can_be_valued(self):
        j,h,m,d=fixture()
        for b in (j['paper_trading'],h):
            row=b['individual_forced']['accounts'][0];row.update(side=0,signed_lots=0)
            row['history'][0].update(side=0,lots=0,event='hard_stop_exit',completion='confirmed_open_exit')
        self.assertEqual(audit(j,h,m,d)['status'],'eligible')
