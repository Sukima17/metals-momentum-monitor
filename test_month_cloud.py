import json,unittest
from copy import deepcopy
from datetime import datetime
from month_cloud import opening_slot,verify
from month_data import HERE,TZ

class Cloud(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r=json.loads((HERE/'dist/month-shadow-data.json').read_text(encoding='utf8'))
    def test_accept_reviewed_seed_and_reject_lost_seal(self):
        verify(self.r,self.r)
        broken=deepcopy(self.r);broken['seals']=[]
        with self.assertRaises(ValueError):verify(broken,self.r)
    def test_reject_history_rewrite_or_lost_account(self):
        broken=deepcopy(self.r);del broken['results']['strict']['CU']
        with self.assertRaises(ValueError):verify(broken,self.r)
        prior=deepcopy(self.r)
        prior['results']['strict']['CU']['books']['model']['fills'].append({'id':'past'})
        with self.assertRaises(ValueError):verify(self.r,prior)
    def test_open_sessions(self):
        def local(day):return datetime.fromisoformat(day+'T08:40').replace(tzinfo=TZ)
        self.assertEqual(opening_slot(local('2026-12-08'),9)[1],'2026-12-08')
        self.assertEqual(opening_slot(local('2026-12-11'),21)[1],'2026-12-14')
        self.assertIsNone(opening_slot(local('2026-09-30'),21))
        self.assertIsNone(opening_slot(local('2026-12-12'),9))
