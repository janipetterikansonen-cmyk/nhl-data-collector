from datetime import date, datetime, timezone
from football_quota_guard import FOOTBALL_LIMIT, ZONE, cycle

def validate(ledger, start):
    if ledger["cycle_start"] != start.isoformat():
        raise ValueError("wrong_cycle")
    baseline = ledger["baseline_reserved"]
    if type(baseline) is not int or not 0 <= baseline <= FOOTBALL_LIMIT:
        raise ValueError("invalid_baseline")
    seen = set()
    total = baseline
    for entry in ledger["reservations"]:
        rid = entry["run_id"]
        if not isinstance(rid,str) or not rid or rid in seen:
            raise ValueError("invalid_run_id")
        seen.add(rid)
        if type(entry["reserved"]) is not int or entry["reserved"] != 2:
            raise ValueError("invalid_reservation")
        total += entry["reserved"]
    if total > FOOTBALL_LIMIT:
        raise ValueError("cap_exceeded")
    return total, seen

def reserve(ledger, start, run_id, now):
    total, seen = validate(ledger,start)
    if not isinstance(run_id,str) or not run_id or run_id in seen:
        raise ValueError("duplicate_or_invalid_run")
    if now.tzinfo is None:
        raise ValueError("missing_timezone")
    day = now.astimezone(ZONE).date()
    if cycle(day)[0] != start:
        raise ValueError("wrong_reservation_cycle")
    for entry in ledger["reservations"]:
        stamp = datetime.fromisoformat(entry["reserved_at"])
        if stamp.tzinfo is None:
            raise ValueError("missing_reservation_timezone")
        if stamp.astimezone(ZONE).date() == day:
            raise ValueError("daily_cap")
    if total + 2 > FOOTBALL_LIMIT:
        raise ValueError("football_cap")
    return {**ledger,"reservations":[*ledger["reservations"],{
        "run_id":run_id,"reserved":2,
        "reserved_at":now.astimezone(timezone.utc).isoformat()}]}

# Caller must persist reservation with compare-and-swap before any odds request.
# Never refund automatically, even on failure. Never auto-initialize a new cycle.
