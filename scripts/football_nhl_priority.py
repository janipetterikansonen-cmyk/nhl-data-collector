"""Conservative football admission policy; not a distributed lock."""
from football_quota_guard import ZONE

def admit(now, nhl_busy, state_verified):
    if now.tzinfo is None:
        return False, "missing_timezone"
    if state_verified is not True or nhl_busy is not False:
        return False, "nhl_busy_or_unknown"
    local = now.astimezone(ZONE)
    if local.hour != 12 or local.minute >= 15:
        return False, "outside_football_window"
    return True, "window_clear"
