"""Shanghai business clock. A quote scan is never a close or a daily OI sample."""
from datetime import timedelta
from allocation_clock import session_next
from refresh_control import trading

PRICE_CRON='*/15 1-3,5-6,13-18 * * 1-5'
PRICE_SLOTS={PRICE_CRON,'0 7 * * 1-5'}
OI_TIME='18:23'

def quote_window(now):
    day=now.date(); hm=now.strftime('%H:%M')
    if '09:00'<=hm<='10:15' or '10:30'<=hm<='11:30' or '13:30'<=hm<='15:03':
        return trading(day)
    if hm>='21:00' or hm<='02:30':
        start=day if hm>='21:00' else day-timedelta(days=1)
        following=start+timedelta(days=1)
        while following.weekday()>4:following+=timedelta(days=1)
        return trading(start) and session_next(start.isoformat())==following.isoformat()
    return False

def oi_day(now):
    return now.date().isoformat() if trading(now.date()) and now.strftime('%H:%M')>=OI_TIME else ''
