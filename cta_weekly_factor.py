"""Point-in-time weekly fund balance overlay for the Kpler-anchored research model."""
from datetime import date

from cta_strength import anchored_strength


WEIGHT = 0.5
MAX_AGE_DAYS = 21


def latest_week(rows, day):
    visible = (r for r in rows if r["date"] <= day and r["available_from"] <= day)
    row = max(visible, key=lambda r: r["date"], default=None)
    if row is None or row["long"] + row["short"] <= 0:
        return None
    age = date.fromisoformat(day) - date.fromisoformat(row["date"])
    return row if age.days <= MAX_AGE_DAYS else None


def balance(row):
    return 100 * (row["long"] - row["short"]) / (row["long"] + row["short"])


def overlay(start, end):
    if start is not None and end is not None:
        return WEIGHT * (balance(end) - balance(start))
    return None


def weekly_audit(audit, weekly):
    records = []
    for pair in audit["holdoutRows"]:
        symbol = pair["symbol"]
        rows = weekly["assets"].get(symbol, [])
        start = latest_week(rows, pair["firstPrice"])
        end = latest_week(rows, pair["lastPrice"])
        shift = overlay(start, end)
        if shift is None or pair["priorIssue"] > pair["lastPrice"]:
            continue
        # Keep the approved holdout independent of later live-price revisions.
        base, final = pair["baseScore"], pair["endScore"]
        reconstructed = anchored_strength(pair["anchor"], base, final, audit["gain"])
        if abs(reconstructed - pair["predicted"]) > 0.003:
            raise ValueError(f"Frozen baseline differs for {symbol}, {pair['issue']}")
        adjusted = anchored_strength(pair["anchor"] + shift, base, final, audit["gain"])
        records.append(dict(symbol=symbol, issue=pair["issue"], source=end["source"],
                            baseline=pair["predicted"], adjusted=round(adjusted, 3),
                            actual=pair["reported"], startWeek=start["date"], endWeek=end["date"]))
    return records
