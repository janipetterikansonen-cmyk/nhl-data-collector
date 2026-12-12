"""Bounded December pilot eligibility; no network or activation side effects."""
from datetime import date
from football_quota_guard import decide, ZONE

START = date(2026, 11, 27)
END = date(2026, 12, 27)
VALID_FROM = "2026-11-27T20:57:41.215706+00:00"

def eligible(now, observed_at, account, reserved, previous_count, lock_verified=False, approved=False):
    if approved is not True or lock_verified is not True:
        return False, "approval_or_lock_missing"
    if now.tzinfo is None or not START <= now.astimezone(ZONE).date() < END:
        return False, "policy_expired_or_invalid_time"
    if account.get("valid_from") != VALID_FROM or account.get("valid_until") is not None:
        return False, "subscription_changed"
    used = account.get("request_count")
    if account.get("request_limit") != 250 or type(used) is not int or type(previous_count) is not int or previous_count < 91 or used < previous_count:
        return False, "account_continuity_unverified"
    if type(reserved) is not int or reserved not in (24, 26, 28, 30):
        return False, "invalid_conservative_balance"
    # This exception is limited to this subscription and date window.
    # The normal reset gate is not modified.
    return decide(now, used, observed_at, reserved, START, reset_confirmed=True)
