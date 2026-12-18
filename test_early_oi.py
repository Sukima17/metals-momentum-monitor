"""No requests, account engine or official files are written by these tests."""
from datetime import datetime
from tempfile import TemporaryDirectory
from pathlib import Path
import json
import os
import unittest
from unittest.mock import patch
from refresh_control import route,TZ
from tools import early_oi as oi

DAY='2026-12-17'
DATES=oi.calendar(DAY)
NEED=[DATES[0]]+DATES[-6:]
NOW=datetime(2026,12,17,16,8,tzinfo=TZ)


def table(dt=DAY,subtotal=100,suffix='2702'):
    return json.dumps(dict(report_date=dt.replace('-',''),o_year_num='240',
        o_curinstrument=[dict(PRODUCTID='cu_f',DELIVERYMONTH=m,OPENINTEREST=n)
                         for m,n in [('2701',70),(suffix,30),('小计',subtotal)]])).encode()


class Early(unittest.TestCase):
    def test_windows(self):
        self.assertEqual([oi.slot(NOW.replace(hour=h,minute=m)) for h,m in
            [(15,59),(16,0),(16,34),(16,35),(17,10),(18,16)]],['','first','first','second','second',''])
        self.assertEqual(oi.slot(NOW.replace(day=19)),'')
        self.assertNotIn(DAY,oi.history(Path('data'),DAY))

    def test_previous_months_do_not_disappear(self):
        legs={d:{'CU2701':70,'CU2702':30} for d in NEED}
        legs[DATES[0]]={'CU2612':130,'CU2701':70}
        rec,kind=oi.choose('CU0',DATES,legs,{})
        self.assertEqual((kind,rec['total_hold'],rec['month']),('exchange',100,-50))
        quotes={t:sum(v.values()) for t,v in legs.items()}
        self.assertEqual(oi.choose('CU0',DATES,legs,quotes)[1],'cross_checked')
        quotes[DATES[0]]=100
        self.assertEqual(oi.choose('CU0',DATES,legs,quotes),(None,'conflict'))
        self.assertEqual(oi.choose('CU0',DATES,legs,{DATES[0]:100}),(None,'conflict'))
        self.assertEqual(oi.choose('SF0',DATES,{},quotes),(None,'missing'))
        self.assertEqual(oi.choose('CU0',DATES,{},quotes)[1],'weighted')
        self.assertEqual(oi.choose('CU0',DATES,{},{}),(None,'missing'))
        legs.pop(DATES[0])
        self.assertEqual(oi.choose('CU0',DATES,legs,{}),(None,'missing'))

    def test_no_shortcut_for_suspect_or_unobserved(self):
        for s in ('SF0','SM0','AO0','PT0','PD0'):
            data={d:{s[:-1]+'2701':70,s[:-1]+'2702':30} for d in NEED}
            self.assertEqual(oi.choose(s,DATES,data,{}),(None,'missing'))
            self.assertEqual(oi.choose(s,DATES,data,dict.fromkeys(NEED,100))[1],'cross_checked')

    def test_no_duplicates_or_unbalanced_or_stale(self):
        self.assertEqual(oi.valid_table('SHFE',DAY,table())['CU0']['CU2702'],30)
        self.assertFalse(oi.valid_table('SHFE',DAY,table(subtotal=101)))
        self.assertFalse(oi.valid_table('SHFE',DAY,table(suffix='2701')))
        with self.assertRaises(ValueError):oi.valid_table('SHFE',DAY,table(DATES[-2]))
        with TemporaryDirectory() as d:
            (Path(d)/'SHFE.raw').write_bytes(table(DATES[-2]))
            self.assertIn('CU0',oi.download_table(('SHFE',DAY),Path(d),lambda k:table(),today=DAY))

    def test_no_account_lane(self):
        r=dict(expected=DAY,book_day=DAY,market_day=DAY,close_complete=True,
               freeze_complete=True,research={'source_gaps':{'品种总持仓':['copper']}})
        for delta in ({},{'freeze_complete':False},{'book_day':DATES[-2]},{'research':{}},{'close_complete':False}):
            result=route(NOW,task='oi-early',proof=r|delta)
            self.assertEqual((result['site'],result['lane'],result['month']),('no' if delta else 'yes','oi','none'))

    def test_one_attempt_per_slot_no_redownload_after_five(self):
        def dry(day,folder,existing):
            return dict(day=day,entries={'CU0':{'total':100}})
        with TemporaryDirectory() as d, patch.object(oi,'compute',side_effect=dry) as check, \
             patch.object(oi,'published',return_value={}),patch.dict(os.environ,GAPS='copper'):
            folder=Path(d)
            self.assertEqual(oi.collect_slot(NOW,folder),dict(store='yes',publish='yes'))
            self.assertNotIn('store',oi.collect_slot(NOW,folder))
            self.assertIn('store',oi.collect_slot(NOW.replace(minute=36),folder))
            self.assertNotIn('store',oi.collect_slot(NOW.replace(hour=17),folder))
            self.assertEqual(check.call_count,2)
            self.assertFalse(oi.collect_slot(NOW.replace(day=18,hour=17),folder))

    def test_verify_again_on_consumer(self):
        with TemporaryDirectory() as d:
            path=Path(d)
            (path/'SHFE.raw').write_bytes(table())
            info=dict(total=100,basis='exchange',quote={},observed=NOW.isoformat())
            packet=dict(day=DAY,dates=DATES,entries={'CU0':info})
            obs=path/'observations.json'
            oi.atomic_json(obs,packet)
            assets=[dict(symbol='CU0',exchange='SHFE',daily_date=DAY,daily_candles=[{'date':t} for t in DATES])]
            self.assertIn('CU0',oi.samples(assets,DAY,NOW,path))
            self.assertFalse(oi.samples(assets,DAY,NOW.replace(minute=7),path))
            self.assertFalse(oi.samples(assets,DAY,NOW.replace(day=18),path))
            info['total']=101
            oi.atomic_json(obs,packet)
            self.assertFalse(oi.samples(assets,DAY,NOW,path))
            info['total']=100
            oi.atomic_json(obs,packet)
            (path/'SHFE.raw').write_bytes(table(subtotal=99))
            self.assertFalse(oi.samples(assets,DAY,NOW,path))
