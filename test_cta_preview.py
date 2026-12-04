"""Regression checks on the actual built preview, reading the same self-contained snapshot as the browser."""
import json
import math
import unittest
from bisect import bisect_right
from cta_preview import DATA,DIST,STEP,SPAN
from cta_strength import StrengthState,anchored_strength
from cta_weekly_factor import latest_week,overlay


class PreviewThresholds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        payload=(DIST/"cta-insights-data.js").read_text(encoding="utf8")
        front,back=payload.split(";\nwindow.CTA_RESEARCH = ",1)
        cls.prices=json.loads(front.split("=",1)[1])
        cls.research=json.loads(back.strip().rstrip(";"))
        cls.seed=json.loads((DATA/"cta-warmup.json").read_text(encoding="utf8"))

    def test_closest_tick_on_all_observed_days(self):
        checked=0
        for asset in self.prices["assets"]:
            book=self.research["assets"][asset["symbol"]]
            state=StrengthState()
            for c in self.seed[asset["symbol"]]:state.advance(c)
            days=[r["date"] for r in asset["history"]]
            source_scores={}
            reports={r["issue"]:r for r in book["reports"]}
            for row in asset["history"]:
                price=row["close"]; scores=state.advance(price)
                data=book["rows"].get(row["date"])
                if data is None:continue
                source_scores[row["date"]]=raw=scores["composite"]
                self.assertAlmostEqual(raw,data["raw"],delta=.00051)
                anchored=data["anchor"]
                if anchored:
                    report=reports[anchored]
                    self.assertLessEqual(anchored,row["date"])
                    anchor_date=days[bisect_right(days,report["end"])-1]
                    base=source_scores[anchor_date]
                    gain=self.research["audit"]["gain"] if row["date"]>=self.research["audit"]["trainEnd"] else 1.
                def project(v):
                    return anchored_strength(report["net"],base,v,gain) if anchored else v
                now=project(raw);self.assertAlmostEqual(now,data["p"],delta=.00051)
                for sign,key in [(1,"u"),(-1,"l")]:
                    tick=book["tick"]; target=now+sign*STEP
                    if sign*now<0:target=min(target,0) if sign>0 else max(target,0)
                    def hits(p):return sign*(project(state.preview(p)["composite"])-target)>=-1e-8
                    point=data[key]
                    if point is None:
                        edge=price*(1+sign*SPAN)/tick
                        edge_price=round((math.floor(edge+1e-7) if sign>0 else math.ceil(edge-1e-7))*tick,8)
                        self.assertFalse(hits(edge_price))
                        continue
                    q,exposure,flat=point
                    self.assertTrue(hits(q))
                    self.assertAlmostEqual(project(state.preview(q)["composite"]),exposure,delta=.00051)
                    if flat:self.assertEqual(q,price)
                    else:
                        neighbour=round(q-sign*tick,8)
                        self.assertFalse(hits(neighbour) if (neighbour-price)*sign>0 else hits(price))
                    checked+=1
        self.assertGreater(checked,5000)

    def test_weekly_fields_are_dated(self):
        for rows in self.research["weekly"]["assets"].values():
            self.assertEqual([r["date"] for r in rows],sorted(set(r["date"] for r in rows)))
            for r in rows:
                self.assertAlmostEqual(r["net"],r["long"]-r["short"],places=2)
                self.assertGreater(r["available_from"],r["date"])

    def test_weekly_overlay_visibility_and_units(self):
        old=dict(date="2026-10-02",available_from="2026-10-07",long=60,short=40)
        new=dict(date="2026-10-09",available_from="2026-10-14",long=70,short=30)
        rows=[new,old]
        self.assertIsNone(latest_week(rows,"2026-10-06"))
        self.assertIs(latest_week(rows,"2026-10-13"),old)
        self.assertIs(latest_week(rows,"2026-10-14"),new)
        self.assertIsNone(latest_week(rows,"2026-10-31"))
        self.assertEqual(overlay(old,new),10)
        self.assertEqual(overlay(new,new),0)
        self.assertIsNone(overlay(None,new))

    def test_weekly_trial_matches_live_estimates_before_next_report(self):
        trial=self.research["weeklyTrial"]
        self.assertTrue(trial)
        checked=0
        for r in trial:
            asset=self.research["assets"][r["symbol"]]
            pair=next(p for p in self.research["audit"]["holdoutRows"] if
                      p["symbol"]==r["symbol"] and p["issue"]==r["issue"])
            entry=asset["rows"][pair["lastPrice"]]
            if entry["anchor"]==pair["priorIssue"]:
                self.assertAlmostEqual(entry["w"]["p"],r["adjusted"],delta=.003)
                self.assertLessEqual(entry["w"]["available"],pair["lastPrice"])
                checked+=1
        self.assertGreater(checked,0)
        self.assertFalse(any("w" in row for row in self.research["assets"]["CU0"]["rows"].values()))
