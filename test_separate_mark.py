import unittest,tempfile
from pathlib import Path
from datetime import datetime
import continuous_official as c

class SeparateMark(unittest.TestCase):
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
