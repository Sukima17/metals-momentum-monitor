import unittest,tempfile
from pathlib import Path
from datetime import datetime
import gzip,json,shutil
from contextlib import ExitStack
from unittest.mock import patch
import continuous_official as c

class SeparateMark(unittest.TestCase):
    def test_verified_daily_close_can_differ_from_last_five_minute_print(self):
        from continuous_mark import mark_snapshot
        day='2026-12-11'
        now=datetime.fromisoformat(day+'T16:50:14+08:00')
        bar=dict(open=80500,high=84100,low=79700,close=83720)
        asset=dict(symbol='LC0',daily_date=day,daily_open=80500,daily_close=83720,
                   daily_candles=[dict(bar,date=day)],live_daily=dict(bar,date=day,confirmed_date=day,
                   status='closed',source_mode='provider_completed_daily',provisional=False),price=83740)
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            def raw(tf, **values):
                (folder/('LC0_'+tf+'.json')).write_text(json.dumps(dict(symbol='LC0',retrieved_at=now.isoformat(),bars=[values])))
            raw('daily',datetime=day,settle=81320,**bar)
            raw('5m',datetime=day+' 15:00:00',close=83740)
            def mark():return mark_snapshot(day,{'assets':[{'symbol':'LC0'}]},{'assets':[asset]},folder,now)
            marked=mark()['assets'][0]
            self.assertEqual((marked['price'],marked['daily_settle']),(83720,81320))
            self.assertEqual(c.mark_prices([marked]),c.mark_prices([dict(asset,price=83720,daily_settle=81320)]))
            self.assertEqual(marked['last_5m_close'],83740)
            asset['live_daily']['provisional']=True
            with self.assertRaises(ValueError):mark()
            asset['live_daily']['provisional']=False
            raw('daily',datetime=day,settle=81320,**dict(bar,close=83600))
            with self.assertRaises(ValueError):mark()

    def test_approved_close_without_next_plan(self):
        from continuous_mark import approved,mark_snapshot
        cfg=c.read(c.ROOT/'config.json');spec=approved();s=mark_snapshot(c.GAP,cfg,{},None)
        self.assertTrue(c.validate_bars(s,c.GAP,cfg,False));self.assertFalse(c.validate_bars(s,c.GAP,cfg,True))
        self.assertEqual(spec['portfolio']['end'],'12213696.49')
        self.assertEqual(len(spec['rows']),20)
    def test_order_without_a_timely_seal_is_not_executable(self):
        from continuous_mark import authorize
        d='2026-12-11';due='2026-12-14';cfg={'assets':[{'exchange':'SHFE'}]}
        head=dict(day=d,stage='frozen',frozen_at=d+'T18:00:00+08:00')
        p={'pending_targets':{'CU0':{'recorded_at':head['frozen_at']}}};i={'CU0':{'pending_lots':2,'pending_recorded_at':head['frozen_at']}}
        authorize(head,p,i,due,cfg)
        for bad in (dict(head,stage='marked'),dict(head,frozen_at=d+'T21:00:00+08:00'),dict(head,frozen_at=d+'T11:00:00+08:00')):
            with self.assertRaises(ValueError):authorize(bad,p,i,due,cfg)
        authorize(dict(head,stage='marked'),{'pending_targets':{}},{'CU0':{'signed_lots':7}},due,cfg)

    def test_mark_then_retry_freeze_then_next_open_and_duplicate_scan(self):
        """Real account engine, isolated synthetic wallet/clock; fixture encryption replaced by file copies."""
        from continuous_mark import authorize
        cfg=c.read(c.ROOT/'config.json')
        seed=gzip.decompress((c.ROOT/'data/continuous-seed-20261209.json.gz').read_bytes()).decode()
        def snap(day,hh='16:00:00'):
            m=json.loads(seed.replace(c.SEED,day));m['generated_at']=day+'T'+hh+'+08:00';return m
        class Clock(datetime):
            current=datetime.fromisoformat('2026-12-11T16:00:00+08:00')
            @classmethod
            def now(cls,tz=None):return cls.current
        with tempfile.TemporaryDirectory() as td,ExitStack() as stack:
            root=Path(td);book=root/'test';days=book/'days';days.mkdir(parents=True)
            private=root/'example.json';public=root/'projection.json';stack.enter_context(patch.object(c.m,'PAPER_PATH',private));stack.enter_context(patch.object(c.m,'PAPER_REPORT_PATH',public))
            stack.enter_context(patch.object(c,'datetime',Clock));stack.enter_context(patch.object(c,'vault',lambda mode,src,dst,stamp:shutil.copyfile(src,dst)))
            def prices_only(day,*args):
                m=snap(day,'15:05:00')
                keys=('daily_date','price','daily_settle','daily_open','daily_close','daily_candles','bar_time')
                m['assets']=[dict(a,**{k:x[k] for k in keys}) for a,x in zip(cfg['assets'],m['assets'])]
                for a in m['assets']:
                    a['last_5m_close']=a['price']
                    a['price']=a['daily_close']
                return m
            stack.enter_context(patch.object(c,'mark_snapshot',prices_only))
            prior=snap(c.GAP);paper=c.m.update_allocation_paper_portfolio(prior['assets'],datetime.fromisoformat(prior['generated_at']),cfg,{})
            state=c.read(private);port,ind=c.schema(state,cfg);port['pending_targets']={}
            for x in ind.values():
                x['awaiting_first_open']=False  # fixture represents the 20 already onboarded accounts
                for k in ('pending_lots','pending_side','pending_signal_date','stop_exit_pending'):x.pop(k,None)
            state['updated_at']=prior['generated_at'];c.m.atomic_json(days/(c.GAP+'.bin'),state)
            c.m.atomic_json(book/'paper.json',paper);shutil.copyfile(public,book/'history.json')
            (days/(c.SEED+'.bin')).write_bytes(b'fixture')
            base=dict(day=c.SEED,previous=c.BASE,previous_state_sha='old',state_sha=c.sha(days/(c.SEED+'.bin')))
            c.unique_file(days/(c.SEED+'.json'),base)
            prev=dict(day=c.GAP,previous=c.SEED,stamp=prior['generated_at'],stage='marked',previous_state_sha=base['state_sha'],state_sha=c.sha(days/(c.GAP+'.bin')),history_sha=c.sha(public),paper_sha=c.sha(book/'paper.json'))
            c.unique_file(days/(c.GAP+'.json'),prev);c.unique_file(book/'head.json',prev)
            x=snap('2026-12-11');today=x['assets'][0];missing=today.pop('allocation_close_inputs')
            def run(k):return c.advance(book,k,Clock.current,cfg,{},root,root)
            self.assertEqual(run(x)['stage'],'marked');hist=c.economics(c.read(book/'history.json'))
            self.assertEqual(run(x)['stage'],'marked');self.assertEqual(hist,c.economics(c.read(book/'history.json')))
            today['allocation_close_inputs']=missing
            # The old fixture includes risk dates only for the selective pool; supply the dated solo levels too.
            for a in x['assets']:a['risk_levels']['source_date']='2026-12-11'
            Clock.current=datetime.fromisoformat('2026-12-11T16:30:00+08:00')
            head=run(x);self.assertEqual(head['stage'],'frozen');self.assertEqual(head['frozen_portfolio'],13)
            self.assertEqual(head['close_differences']['SS0'],{'daily_close':13685,'last_5m_close':13680})
            self.assertEqual(c.economics(c.read(book/'history.json')),hist);self.assertEqual(head,run(x))
            staged=c.read(c.day_state(book,head['day']).with_suffix('.bin'));p,ac=c.schema(staged,cfg);authorize(head,p,ac,'2026-12-14',cfg)
            Clock.current=datetime.fromisoformat('2026-12-14T22:00:00+08:00');n=snap('2026-12-14')
            late=run(n);self.assertEqual(late['stage'],'marked');self.assertEqual(late['frozen_portfolio'],0);self.assertEqual(run(n),late)
            end=c.read(c.day_state(book,late['day']).with_suffix('.bin'));p1,ac1=c.schema(end,cfg)
            for s,o in p['pending_targets'].items():self.assertEqual(p1['positions'].get(s,0),o['target_lots'])
            self.assertFalse(any(a.get('pending_lots') is not None or a.get('stop_exit_pending') for a in ac1.values()))
