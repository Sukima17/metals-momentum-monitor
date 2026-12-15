from pathlib import Path
import tempfile,unittest
from tools.site_inventory import resources, sha, PageRefs

class Inventory(unittest.TestCase):
    def test_a_missing_challenger_cannot_borrow_original_close_date(self):
        from site_health import account_modules
        d='2026-12-15'
        groups={key:dict(marked=1,accounts=1,targets=1,frozen=1,missing=[])
                for key in ['original','overview_method_v1','overview_four_v1','solo']}
        groups['overview_method_v1'].update(marked=0,frozen=0,missing=['copper'])
        groups['solo'].update(marked=0,frozen=0,missing=['copper'],missing_marks=['copper'])
        checks=account_modules(dict(groups=groups,day=d),['copper'],['copper'])
        self.assertEqual(checks['择优组合＋逐品种账户']['total'],4)
        self.assertEqual(checks['择优组合＋逐品种账户']['ready'],2)
        self.assertEqual(checks['下期目标逐项冻结']['missing'],['总览适配盘/copper','逐品种/copper'])
        self.assertEqual(checks['三择优盘与账本核对']['ready'],2)
    def test_health_may_link_to_manifest_currently_being_built(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'data-health.html').write_text('<a href="site-audit.json">')
            self.assertEqual(resources(p)[0]['data-health.html'],['site-audit.json'])
    def test_new_page_with_missing_data_fails_even_if_homepage_works(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'index.html').write_text('<a href="new.html">')
            (p/'new.html').write_text('<script src="missing.js?v=2"></script>')
            with self.assertRaisesRegex(ValueError,'missing.js'):resources(p)
    def test_nested_paths_and_offsite_references(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'sub').mkdir();(p/'sub/index.html').write_text('<a href="../s.csv"><a href="https://example.com/"><a href="#top">')
            (p/'s.csv').write_text('x\n1');pages,files=resources(p)
            self.assertEqual(pages['sub/index.html'],['s.csv']);self.assertEqual(files['s.csv'],sha((p/'s.csv').read_bytes()))
