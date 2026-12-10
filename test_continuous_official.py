"""Release guards for the continuous-price handoff; never open or write a real book."""
from copy import deepcopy
import gzip, json, tempfile, unittest
from pathlib import Path
import continuous_official as c

class Handoff(unittest.TestCase):
    def test_reviewed_seed_not_a_later_quote(self):
        cfg=c.read(c.ROOT/'config.json')
        s=json.loads(gzip.decompress((c.ROOT/'data/continuous-seed-20261209.json.gz').read_bytes()))
        self.assertTrue(c.validate_bars(s,c.SEED,cfg))
        self.assertFalse(c.validate_bars(s,c.GAP,cfg))
        s['assets'][0]['bar_time']=c.SEED+' 21:05:00'
        self.assertFalse(c.validate_bars(s,c.SEED,cfg))

    def test_gap_is_hold_not_liquidate_or_backdate(self):
        cfg={'assets':[{'symbol':'CU0'}]}
        p={'initial_cash':10000000,'positions':{'CU0':-7},'pending_targets':{}}
        a={'last_confirmed_date':c.SEED,'signed_lots':-7}
        s={'allocation_portfolio_v1':p,'individual_forced_v1':{'accounts':{'CU0':a}}}
        orig=deepcopy(s);c.check_orders(s,cfg,c.SEED,c.GAP);self.assertEqual(orig,s)
        for lots in (0,-7,-8):
            a.update(pending_signal_date=c.SEED,pending_lots=lots)
            with self.assertRaises(ValueError):c.check_orders(s,cfg,c.SEED,c.GAP)
        s['individual_forced_v1']['accounts'].clear()
        with self.assertRaises(ValueError):c.check_orders(s,cfg,c.SEED,c.GAP)

    def test_reject_overwrite_and_checkpoint_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);days=p/'days';days.mkdir()
            state=days/(c.SEED+'.bin');state.write_bytes(b'state')
            for n in ('paper','history'):c.unique_file(p/(n+'.json'),{'example':n})
            r=dict(day=c.SEED,previous=c.BASE,previous_state_sha='base',state_sha=c.sha(state),
                   paper_sha=c.sha(p/'paper.json'),history_sha=c.sha(p/'history.json'))
            c.unique_file(days/(c.SEED+'.json'),r);c.unique_file(p/'head.json',r)
            self.assertEqual(c.validate_head(p),r)
            with self.assertRaises(FileExistsError):c.unique_file(days/(c.SEED+'.json'),r)
            state.write_bytes(b'broken')
            with self.assertRaises(ValueError):c.validate_head(p)
