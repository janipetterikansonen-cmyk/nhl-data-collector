from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo

LIMIT = 250
FOOTBALL_LIMIT = 30
BUFFER = 34
ZONE = ZoneInfo("Europe/Helsinki")

def cycle(day):
    start = day.replace(day=27)
    if day < start:
        start = (day.replace(day=1)-timedelta(days=1)).replace(day=27)
    end = (start.replace(day=28)+timedelta(days=4)).replace(day=27)
    return start, end

def decide(now, used, observed_at, football_used, ledger_cycle, reset_confirmed=False):
    if now.tzinfo is None or observed_at is None or observed_at.tzinfo is None:
        return False, "missing_timezone_or_observation"
    now = now.astimezone(ZONE)
    start, end = cycle(now.date())
    if not reset_confirmed or ledger_cycle != start:
        return False, "unconfirmed_cycle"
    age = (now-observed_at).total_seconds()
    if not 0 <= age <= 300 or observed_at.astimezone(ZONE).date() != now.date():
        return False, "stale_observation"
    if type(used) is not int or type(football_used) is not int or not 0 <= football_used <= used <= LIMIT:
        return False, "invalid_usage"
    if football_used + 2 > FOOTBALL_LIMIT:
        return False, "football_cap"
    # Reserve all six slots today as well, plus reset day because reset hour is unknown.
    reserve = 6 * ((end-now.date()).days+1)
    if LIMIT-used < reserve+BUFFER+2:
        return False, "insufficient_reserve"
    return True, "within_budget"
