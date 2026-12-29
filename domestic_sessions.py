"""Shanghai-local session dates for the domestic futures in config.json."""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from allocation_clock import HOLIDAYS, session_next

DAY_ONLY = frozenset(("LC", "SF", "SM", "PT", "PD"))
NIGHT_MINUTES = {
    **dict.fromkeys(("AG", "AU"), 330),
    **dict.fromkeys(("CU", "AL", "AO", "ZN", "PB", "NI", "SN", "SS"), 240),
    **dict.fromkeys(("I", "J", "JM", "RB", "HC"), 120),
}


def is_trading_day(day: date) -> bool:
    return (day.year in HOLIDAYS and day.weekday() < 5
            and day.isoformat()[5:] not in HOLIDAYS[day.year])


def night_day(start: date) -> str | None:
    """Friday night trades for Monday. A holiday cancels the preceding night."""
    due = session_next(start.isoformat())
    if not due:
        return None
    following = start + timedelta(days=1)
    while following.weekday() >= 5:
        following += timedelta(days=1)
    return due if due == following.isoformat() else None


def session_day(stamp: datetime, root: str | None = None) -> str | None:
    """Map a Shanghai wall-clock time to its trading date. None root = market-wide."""
    if root is not None and root not in NIGHT_MINUTES and root not in DAY_ONLY:
        return None
    if stamp.tzinfo is not None:
        stamp = stamp.astimezone(ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)
    day, clock = stamp.date(), stamp.time()
    if (time(9) <= clock <= time(10, 15) or time(10, 30) <= clock <= time(11, 30)
            or time(13, 30) <= clock <= time(15)):
        return day.isoformat() if is_trading_day(day) else None
    if time(2, 30) < clock < time(21) or root in DAY_ONLY:
        return None
    start = day if clock >= time(21) else day - timedelta(days=1)
    minutes = NIGHT_MINUTES[root] if root else max(NIGHT_MINUTES.values())
    end = datetime.combine(start, time(21)) + timedelta(minutes=minutes)
    return night_day(start) if stamp <= end else None
