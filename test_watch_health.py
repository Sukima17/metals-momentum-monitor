import unittest
from datetime import datetime
from refresh_control import TZ
from refresh_cadence import quote_session, oi_slot
from tools.refresh_watchdog import quote_decision,close_decision
from intraday_prices import combine
from refresh_control import quality_state

def ts(s):return datetime.fromisoformat(s).replace(tzinfo=TZ)
class Health(unittest.TestCase):
    def test_approved_hold_is_limited_to_two_books_on_one_day(self):
        now=ts('2026-12-17 00:30')
        counts={'original':13,'solo':20,'overview_method_v1':0,'overview_four_v1':0}
        r=dict(intent='restore-1216',expected='2026-12-16',freeze_complete=False,close_complete=True,
               missing=[],research=dict(research_complete=True),account_receipt=dict(marked=23,
               next_session='2026-12-17',groups={k:dict(frozen=v) for k,v in counts.items()}))
        self.assertEqual(quality_state(r,None,now),'known-gap')
        for patch in (dict(intent='auto'),dict(expected='2026-12-17'),dict(close_complete=False),dict(missing=['new'])):
            self.assertEqual(quality_state(dict(r,**patch),None,now),'incident')
        r['account_receipt']['groups']['original']['frozen']=12
        self.assertEqual(quality_state(r,None,now),'incident')

    def test_product_clock(self):
        self.assertIsNone(quote_session(ts("2026-12-14 12:00"),"CU0"))
        self.assertIsNone(quote_session(ts("2026-12-14 22:15"),"LC0"))
        self.assertIsNone(quote_session(ts("2026-12-12 01:40"),"CU0"))
        self.assertIsNotNone(quote_session(ts("2026-12-12 01:40"),"AG0"))
        self.assertIsNone(quote_session(ts("2026-12-13 01:40"),"AG0"))
    def test_stale_regardless_of_collection_stamp_and_no_double_dispatch(self):
        now=ts("2026-12-14 10:08")
        rows={"CU0":{"bar_time":"2026-12-11 15:00:00"},"AL0":{"bar_time":"2026-12-14 10:05:00"}}
        r=quote_decision(now, list(rows), rows, [], {})
        self.assertEqual((r["action"],r["missing"]),("dispatch",["CU0"]))
        self.assertEqual(quote_decision(now,list(rows),rows,[],{r["key"]:now.isoformat()})["action"],"alert")
        self.assertEqual(quote_decision(now,list(rows),rows,[{"status":"queued"}],{})["action"],"running")
        self.assertEqual(quote_decision(ts("2026-12-14 10:35"),list(rows),rows,[],{})["action"],"idle")
    def test_two_oi_slots(self):
        self.assertEqual([oi_slot(ts("2026-12-14 "+h)) for h in ("17:00","18:23","19:00","20:20")],["","primary","primary","retry"])
    def test_first_closed_bar_and_last_bar_recovery(self):
        stale={'CU0':{'bar_time':'2026-12-15 11:30:00'}}
        for hm,action in [('13:34','idle'),('13:36','dispatch'),('15:12','dispatch'),('16:35','idle')]:
            self.assertEqual(quote_decision(ts("2026-12-15 "+hm),['CU0'],stale,[],{})['action'],action)
        valid={'CU0':{'bar_time':'2026-12-15 15:00:00'}}
        self.assertEqual(quote_decision(ts("2026-12-15 15:40"),['CU0'],valid,[],{})['action'],'fresh')
    def test_partial_feed_never_regresses_other_symbols(self):
        old={'base_snapshot':'a','rows':{'CU0':{'bar_time':'10:15','live_daily':{'date':'old'}},'AL0':{'bar_time':'10:10'}}}
        new={'base_snapshot':'b','rows':{'CU0':{'bar_time':'10:05'}}}
        rows=combine(old,new)['rows']
        self.assertEqual(rows,{'CU0':{'bar_time':'10:15'},'AL0':{'bar_time':'10:10'}})
    def test_account_gap_never_dispatches_a_book_writer(self):
        d='2026-12-14';r={'expected':d,'market_day':d,'book_day':'2026-12-11','freeze_complete':False,'research':{'expected':d,'research_complete':True}}
        c=close_decision(ts(d+' 15:20'),r,False,{})
        self.assertEqual((c['action'],c['task'],c['accounts']),('fresh','','盯市未齐'))
        r['research']['source_gaps']={'品种总持仓':['copper']}
        self.assertEqual(close_decision(ts(d+' 18:35'),r,False,{})['task'],'oi-only')
        self.assertEqual(close_decision(ts(d+' 20:35'),{},False,{})['action'],'alert')
    def test_adapter_distinguishes_failed_publication_from_stale_provider(self):
        d=ts('2026-12-14 10:08');run={'created_at':d.isoformat(),'id':123,'status':'completed','conclusion':'success'}
        for pub,expected in [('123','已发布，行情源报价仍旧'),('122','任务已结束，公网尚未见对应发布')]:
            self.assertEqual(quote_decision(d,['CU0'],{},[run],{},pub)['reason'],expected)
    def test_final_oi_gap_does_not_turn_green(self):
        d='2026-12-14';r=dict(expected=d,close_complete=True,oi_attempt_day=d,oi_attempt_slot='retry',research={'source_gaps':{'品种总持仓':['nickel']}})
        self.assertEqual(quality_state(r,'',ts(d+' 20:42')),'incident')
