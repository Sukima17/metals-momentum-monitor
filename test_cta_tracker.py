from datetime import date, datetime
import unittest

from cta_tracker import apply_reports, check_prior_sessions, closed_through, observed_closes, positions


class CtaTests(unittest.TestCase):
    def test_anchor_clips_each_step_and_stops_at_an_unverifiable_change(self):
        rows=[dict(date=f"2026-11-{d}",change=move,net=0) for d,move in
              [(20,0),(23,0),(24,-25),(25,12.5),(26,None),(27,25)]]
        apply_reports(rows,[{"issue":"2026-11-23","end":"2026-11-23","net":-91}],set())
        self.assertEqual([r.get("tracked") for r in rows],[None,-91,-100,-87.5,None,None])
        self.assertEqual([r.get("trackedChange") for r in rows],[None,None,-9,12.5,None,None])

    def test_reports_activate_only_after_publication_and_respect_local_holidays(self):
        rows=[dict(date=f"2026-11-{d}",change=10,net=0) for d in (20,23,24,25,27,30)]
        reports=[dict(issue="2026-11-24",end="2026-11-20",net=-70),
                 dict(issue="2026-11-30",end="2026-11-26",net=30)]
        apply_reports(rows,reports,{r["date"] for r in rows})
        self.assertEqual([r.get("tracked") for r in rows],[None,None,-50,-40,-30,50])
        self.assertEqual(rows[-1]["trackedChange"],10)

    @staticmethod
    def series(prices):
        from datetime import timedelta
        return [((date(2024, 1, 1) + timedelta(days=i)).isoformat(), p) for i, p in enumerate(prices)]

    def test_warmup_and_direction(self):
        self.assertEqual(positions(self.series(range(127))), [])
        for path, net in ((range(1, 181), 100), (range(180, 0, -1), -100), ([100] * 180, 0)):
            rows = positions(self.series(path))
            self.assertIsNone(rows[0]["change"])
            self.assertEqual((rows[-1]["net"], rows[-1]["change"]), (net, 0))

    def test_channel_exit_and_no_future_prices(self):
        original = list(range(100, 280))
        prefix = positions(self.series(original))
        extended = positions(self.series(original + [268, 100, 200]))
        self.assertEqual(extended[:len(prefix)], prefix)
        self.assertEqual(extended[-3]["votes"][-2:], [0, 1])
        self.assertEqual(extended[-2]["votes"][-2:], [-1, -1])
        self.assertEqual(extended[-2]["change"], extended[-2]["net"] - extended[-3]["net"])

    def test_closed_dates_at_retrieval(self):
        cn = {"zone":"Asia/Shanghai", "basis":"主连"}
        us = {"zone":"America/New_York", "basis":"CFD"}
        for asset, stamp, expected in [
            (cn, "2026-12-04T14:59:00+08:00", "2026-12-03"),
            (cn, "2026-12-04T15:05:00+08:00", "2026-12-04"),
            (us, "2026-12-04T06:30:00+08:00", "2026-12-02"),
            (us, "2026-12-04T08:00:00+08:00", "2026-12-03"),
            (us, "2026-07-17T06:00:00+08:00", "2026-07-16"),
        ]:
            self.assertEqual(str(closed_through(asset, datetime.fromisoformat(stamp))), expected)

    def test_missing_conflict_and_no_forward_fill(self):
        def quote(day, close):
            return {"date":day, "close":close}
        day = date(2026,12,3)
        r = quote(str(day),100)
        self.assertEqual(observed_closes({"bars":[r,r,quote("2026-12-04",102)]},day), [(str(day),100)])
        for bad in (float("nan"), 0, -1, 101):
            with self.assertRaises(ValueError):
                observed_closes({"bars":[r,quote(str(day),bad)]}, day)
        rows = [{"date":"2026-12-01","prior":None,"change":None},
                {"date":"2026-12-03","prior":"2026-12-01","change":25}]
        check_prior_sessions([{"exchange":"SHFE","history":rows},{"exchange":"SHFE",
                             "history":[{"date":"2026-12-02","prior":"2026-12-01","change":0}]}])
        self.assertIsNone(rows[-1]["change"])


if __name__ == "__main__":
    unittest.main()
