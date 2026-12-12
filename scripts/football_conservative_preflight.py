"""Conservative pilot checks for a future locked production integration."""
from football_conservative_policy import eligible, START
from football_quota_ledger import validate

def check(ledger, now, observed_at, account, lock_verified=False, approved=False):
    if ledger.get("status") != "conservative_pilot_verified" or ledger.get("baseline_reserved") != 24:
        return False, "conservative_ledger_unverified", None
    if ledger.get("reset_confirmed") is not False:
        return False, "unexpected_reset_status", None
    try:
        total, _ = validate(ledger, START)
        allowed, reason = eligible(now, observed_at, account, total,
            ledger.get("last_verified_account_count"), lock_verified, approved)
    except (ValueError, TypeError, KeyError, AttributeError):
        return False, "invalid_pilot_state", None
    return allowed, reason, total if allowed else None
