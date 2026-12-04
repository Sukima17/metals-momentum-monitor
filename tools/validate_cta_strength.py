"""Replay the 23 core report markets with a date-blocked, one-time gain selection."""

import argparse
import csv
import hashlib
import json
import sys
from bisect import bisect_right
from collections import Counter
from datetime import date
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from cta_strength import StrengthState, anchored_strength


TRAIN_END = "2026-10-08"
GAIN_GRID = (0.5, 1.0, 1.5, 2.0, 3.0)
EVENT_BAND = 4.5
MODELS = ("continuous", "legacy", "hold")
VOTE_GROUPS = {"short": (0, 3, 6), "medium": (1, 4, 7), "long": (2, 5)}


def event(predicted, actual):
    def side(move):
        return int(move >= EVENT_BAND) - int(move <= -EVENT_BAND)
    p, a = side(predicted), side(actual)
    if p == a:
        return "hit" if a else "bothFlat"
    if not a:
        return "falseAlarm"
    return "opposite" if p else "miss"


def estimate(row, model, gain):
    if model == "continuous":
        final = anchored_strength(row["anchor"], row["base"], row["last"], gain)
        previous = anchored_strength(row["anchor"], row["base"], row["previous"], gain)
        return final, final - previous
    if model == "legacy":
        return row["legacy"], row["legacyDaily"]
    return row["anchor"], 0


def score(rows, model, gain):
    errors, intervals, daily = [], Counter(), Counter()
    for r in rows:
        pos, move = estimate(r, model, gain)
        errors.append(abs(pos - r["reported"]))
        intervals[event(pos - r["anchor"], r["reported"] - r["anchor"])] += 1
        if r["legacyDaily"] is not None:
            daily[event(move, r["reportedDaily"])] += 1
    keys = ("hit", "miss", "opposite", "falseAlarm", "bothFlat")
    return dict(n=len(rows), mae=round(mean(errors), 5), intervalEvents={k: intervals[k] for k in keys},
                dailyEvents={k: daily[k] for k in keys}, dailyN=daily.total())


def read_model_history(path, end):
    record = json.loads(path.read_bytes())
    by_day = {}
    for bar in record["bars"]:
        day = bar.get("date") or bar["datetime"][:10]
        if day > end or date.fromisoformat(day).weekday() >= 5:
            continue
        close = float(bar["close"])
        if day in by_day and close != by_day[day]:
            raise ValueError(f"Conflicting close: {path.name} {day}")
        by_day[day] = close
    state, history = StrengthState(), {}
    for day, close in sorted(by_day.items()):
        strengths = state.advance(close)
        if strengths:
            history[day] = (close, strengths)
    digest = hashlib.sha256(json.dumps(sorted(by_day.items()), separators=(",", ":")).encode()).hexdigest()
    return history, dict(first=min(by_day), last=max(by_day), bars=len(by_day),
                         closesSha256=digest, source=record.get("url") or record.get("source"),
                         retrieved=record.get("retrieved_at"))


def comparison(rows, gain):
    return dict(n=len(rows), **{m: score(rows, m, gain)["mae"] for m in MODELS})


def validate(raw_dir):
    review = ROOT / "dist" / "cta-review"
    detail = review / "period-detail.csv"
    with detail.open(encoding="utf-8-sig", newline="") as f:
        core = [row for row in csv.DictReader(f) if row["Scope"] == "Core"]
    reports_path = ROOT / "data" / "cta-reports.json"
    reports = {r["issue"]: r["markets"] for r in json.loads(reports_path.read_bytes())}
    issues = sorted({r["Issue"] for r in core})
    holdout = [issue for issue in issues if issue > TRAIN_END]
    snapshots = {issue: json.loads(next(review.rglob("*_"+issue+".json")).read_bytes()) for issue in issues}
    # These original eight votes are independent of model selection; used only to compare saturation.
    payload = (ROOT / "dist" / "cta-data.js").read_text(encoding="utf-8").split("=", 1)[1].strip().rstrip(";")
    votes = {a["symbol"]: {r["date"]: r.get("votes") for r in a["history"]} for a in json.loads(payload)["assets"]}
    end = max(row["Last price date"] for row in core)
    history, lineage, days = {}, {}, {}
    for sym in sorted({row["Symbol"] for row in core}):
        path = raw_dir / (sym + "_daily.json" if sym.endswith("0") else f"cta-foreign/{sym}.json")
        history[sym], lineage[sym] = read_model_history(path, end)
        days[sym] = list(history[sym])

    rows, sat = [], {k: Counter() for k in (*VOTE_GROUPS, "composite")}
    exclusions = []
    for r in core:
        issue, prior, sym = r["Issue"], r["Prior issue"], r["Symbol"]
        first, last = r["First price date"], r["Last price date"]
        archived = snapshots[issue]["forecast"][sym]
        a, b = reports[prior][sym], reports[issue][sym]
        anchor, reported = a["net"], b["net"]
        if not (a["end"] <= prior <= last <= b["end"] <= issue):
            raise ValueError(f"Prior report unavailable at evaluation cutoff: {issue} {sym}")
        if (a["end"], b["end"], anchor, reported) != (r["Prior cutoff"], r["Target cutoff"], float(r["Anchor (%)"]), float(r["Reported (%)"])):
            raise ValueError(f"Report and archived row disagree: {issue} {sym}")
        hd, hd_days = history[sym], days[sym]
        start = bisect_right(hd_days, a["end"])
        path = hd_days[start:bisect_right(hd_days, b["end"])]
        if not start or not path or first != hd_days[start-1] or last not in hd:
            exclusions.append(dict(issue=issue, symbol=sym, reason="unmatched cutoff/warm-up"))
            continue
        archive_prices = [(v["date"], v["close"]) for v in archived["path"]]
        if path[-1] != last or len(path) != int(r["Sessions"]) or [(d, hd[d][0]) for d in path] != archive_prices:
            raise ValueError(f"Observed dates/prices differ from frozen report replay: {issue} {sym}")
        if archived["estimate"] != float(r["Tracked estimate (%)"]) or archived["seed"] != anchor:
            raise ValueError(f"Archived legacy estimate differs: {issue} {sym}")
        prev = path[-2] if len(path) > 1 else first
        daily = r["Tracked daily move (pp)"]
        rows.append(dict(issue=issue, symbol=sym, prior=prior, anchor=anchor, reported=reported,
                         priorCutoff=a["end"], targetCutoff=b["end"], firstPrice=first, lastPrice=last,
                         sourcePage=int(r["Source page"]),
                         reportedDaily=b["change"], legacy=float(r["Tracked estimate (%)"]),
                         legacyDaily=float(daily) if daily else None, base=hd[first][1]["composite"],
                         previous=hd[prev][1]["composite"], last=hd[last][1]["composite"]))
        if issue not in holdout:
            continue
        for day in path:
            v = votes[sym].get(day)
            if not v or len(v) != 8:
                raise ValueError(f"Missing eight-vote baseline: {day} {sym}")
            for name, indices in {**VOTE_GROUPS, "composite": tuple(range(8))}.items():
                raw = 100 * sum(v[i] for i in indices) / len(indices)
                sat[name]["n"] += 1
                sat[name]["legacy"] += int(abs(raw) >= 90)
                sat[name]["continuous"] += int(abs(hd[day][1][name]) >= 90)
    train = [row for row in rows if row["issue"] <= TRAIN_END]
    test = [row for row in rows if row["issue"] > TRAIN_END]
    grid = {g: score(train, "continuous", g)["mae"] for g in GAIN_GRID}
    gain = min(GAIN_GRID, key=grid.get)
    train_scores = {m: score(train, m, gain) for m in MODELS}
    test_scores = {m: score(test, m, gain) for m in MODELS}
    by_issue = {i: comparison([r for r in rows if r["issue"] == i], gain) for i in issues}
    wins = sum(by_issue[i]["continuous"] < by_issue[i]["legacy"] for i in holdout)
    selected = ("continuous" if test_scores["continuous"]["mae"] < min(test_scores["legacy"]["mae"], test_scores["hold"]["mae"])
                and wins > len(holdout)/2 else "legacy")
    cases = []
    for r in test:
        predicted, day_move = estimate(r, "continuous", gain)
        cases.append(dict(issue=r["issue"], symbol=r["symbol"], anchor=r["anchor"],
                          reported=r["reported"], predicted=round(predicted, 3), legacy=r["legacy"],
                          error=round(abs(predicted-r["reported"]), 3), priorIssue=r["prior"],
                          priorCutoff=r["priorCutoff"], targetCutoff=r["targetCutoff"],
                          firstPrice=r["firstPrice"], lastPrice=r["lastPrice"], page=r["sourcePage"],
                          baseScore=round(r["base"], 3), endScore=round(r["last"], 3),
                          dailyEstimate=round(day_move, 3) if r["legacyDaily"] is not None else None,
                          dailyLegacy=r["legacyDaily"], dailyReported=r["reportedDaily"]))
    return dict(version=1, metric="absolute report-position error in percentage points",
                basis="Close-conditioned retrospective tracking; later cutoffs use later observed closes. Same frozen dates/prices as archived estimates.",
                trainStart=issues[0], trainEnd=TRAIN_END, trainIssues=[i for i in issues if i <= TRAIN_END],
                holdoutIssues=holdout, gain=gain, gainGridTrainingMAE=grid, eventBand=EVENT_BAND,
                selected=selected, gate="Holdout MAE below both benchmarks and a majority of holdout reports with lower MAE than legacy.",
                periodWinsOverLegacy=wins, train=train_scores, holdout=test_scores, byIssue=by_issue,
                bySymbol={s: comparison([r for r in test if r["symbol"] == s], gain) for s in sorted({r["symbol"] for r in test})},
                saturation={"threshold":90, "sample":"held-out instrument/sessions", **{k:dict(v) for k,v in sat.items()}},
                worstHoldout=sorted(cases, key=lambda c:-c["error"])[:5], holdoutRows=cases, exclusions=exclusions,
                sourceHashes={"detailSha256":hashlib.sha256(detail.read_bytes()).hexdigest(),
                              "reportsSha256":hashlib.sha256(reports_path.read_bytes()).hexdigest()},
                quoteLineage=lineage)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", required=True, type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "cta-model-validation.json")
    args = parser.parse_args()
    audit = validate(args.raw_dir)
    args.output.write_text(json.dumps(audit, ensure_ascii=False, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    print(audit["gain"], audit["selected"], audit["holdout"])
