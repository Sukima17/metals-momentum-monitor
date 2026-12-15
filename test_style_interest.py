import unittest
from datetime import date
from style_interest import monthly_close, parse


class InterestTest(unittest.TestCase):
    def test_completed_only(self):
        def row(d, value):
            return ",".join([d] + ["0"]*11 + [str(value)])
        data = {"data":{"code":"cufi","klines":[row("2026-12-14", 0), row("2026-12-15", 600)]}}
        self.assertEqual(parse(data, "cufi", date(2026,12,14)), {"2026-12-14":0})
        with self.assertRaises(ValueError):
            parse(data, "alfi", date(2026,12,15))
        data["data"]["klines"].append(row("2026-12-15", 400))
        with self.assertRaises(ValueError):
            parse(data, "cufi", date(2026,12,15))

    def test_incomplete_mixed_duplicate_or_stale_legs_are_not_totals(self):
        day="2026-12-15"
        legs=[dict(symbol=s, latest_hold=i, as_of=day) for i,s in enumerate(["JM2701","JM2705"],1)]
        record=dict(mode="aggregate_all_contracts",contract_count=2,as_of=day,coverage_pct=100,constituents=legs)
        self.assertEqual(monthly_close(record, "JM0", day), 3)
        for invalid in [dict(record,coverage_pct=90),dict(record,contract_count=3),
                        dict(record,mode="continuous_proxy"),dict(record,constituents=[legs[0]]*2)]:
            self.assertIsNone(monthly_close(invalid, "JM0", day))
        for override in [dict(symbol="J2705"),dict(symbol="JM0"),dict(as_of="2026-12-14"),dict(latest_hold=-4)]:
            test=dict(record,constituents=[legs[0],dict(legs[1],**override)])
            self.assertIsNone(monthly_close(test,"JM0",day))
