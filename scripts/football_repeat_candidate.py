"""Offline-only candidate for two explicitly approved December runs."""
from datetime import date
from football_quota_guard import ZONE
from football_quota_ledger import validate

START = date(2026, 11, 27)
SLOTS = {date(2026, 12, 18): 26, date(2026, 12, 21): 28}
PILOT = "49260453451-1"

def admit_repeat(now, ledger, approved=False, lock_verified=False):
    if approved is not True or lock_verified is not True:
        return False, "approval_or_lock_missing"
    if now.tzinfo is None:
        return False, "missing_timezone"
    local = now.astimezone(ZONE)
    if local.date() not in SLOTS or local.hour != 12 or local.minute >= 15:
        return False, "outside_approved_slot"
    if ledger.get("status") != "conservative_pilot_verified" or ledger.get("baseline_reserved") != 24:
        return False, "ledger_audit_pending"
    try:
        total, seen = validate(ledger, START)
    except (ValueError, KeyError, TypeError):
        return False, "invalid_ledger"
    if PILOT not in seen or total != SLOTS[local.date()]:
        return False, "unexpected_reservation_total"
    return True, "candidate_slot_clear"
