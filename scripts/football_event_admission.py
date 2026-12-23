"""Pure, fail-closed admission for a separately approved bounded event pilot."""
from datetime import date, datetime, time
from football_conservative_policy import START, END
from football_quota_guard import ZONE, FOOTBALL_LIMIT
from football_quota_ledger import validate, reserve

OWNER = 355987350
INITIAL_PILOT = "49260453451-1"
REPO = "janipetterikansonen-cmyk/nhl-data-collector"
WINDOW_START, WINDOW_END = time(12, 2), time(12, 15)
BODY = "Approved bounded football collection trigger."
POLICY_PATH = "data/football/event-pilot-approval.json"

def aware(stamp):
    return isinstance(stamp, datetime) and stamp.tzinfo is not None and stamp.utcoffset() is not None

def parse_stamp(stamp):
    result = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    if not aware(result):
        raise ValueError("naive timestamp")
    return result

def window(stamp, day):
    if not aware(stamp):
        return False
    local = stamp.astimezone(ZONE)
    return local.date() == day and WINDOW_START <= local.time() < WINDOW_END

def expected_title(day):
    return "Football approved collection " + day.isoformat()

def check_signal(now, event, context, policy):
    """No lock, network, credentials or side effects. Exact owner and approved slot."""
    try:
        if not aware(now):
            return False, "missing_timezone"
        if not isinstance(policy, dict) or policy.get("approved") is not True:
            return False, "event_pilot_disabled"
        if policy.get("cycle_start") != START.isoformat() or policy.get("expires_before") != END.isoformat():
            return False, "unapproved_cycle"
        approved_at = parse_stamp(policy["approved_at"])
        day = now.astimezone(ZONE).date()
        if not START <= day < END or not window(now, day):
            return False, "outside_approved_slot"
        slots = policy["slots"]
        if not isinstance(slots, list) or not slots or len(set(slots)) != len(slots) or day.isoformat() not in slots:
            return False, "date_not_approved"
        max_credits = policy["max_additional_reserved"]
        baseline = policy["baseline_total"]
        if type(max_credits) is not int or max_credits not in (2,4) or len(slots)*2 != max_credits:
            return False, "invalid_event_budget"
        if type(baseline) is not int or baseline not in (26,28) or baseline + max_credits > FOOTBALL_LIMIT:
            return False, "invalid_event_baseline"
        baseline_ids = policy["baseline_run_ids"]
        if (not isinstance(baseline_ids, list) or not all(isinstance(v,str) and v for v in baseline_ids)
                or len(set(baseline_ids)) != len(baseline_ids) or len(baseline_ids) != (baseline-24)//2
                or INITIAL_PILOT not in baseline_ids):
            return False, "invalid_event_baseline_ids"
        for slot in slots:
            d = date.fromisoformat(slot)
            if not START <= d < END or approved_at > datetime.combine(d, WINDOW_START, ZONE):
                return False, "invalid_approved_slot"
        if context["event_name"] != "issues" or context["ref"] != "refs/heads/main" or context["run_attempt"] != "1":
            return False, "wrong_event_ref_or_retry"
        if context["repository"] != REPO or event["repository"]["full_name"] != REPO:
            return False, "wrong_repository"
        issue = event["issue"]
        if event["action"] != "opened" or "pull_request" in issue:
            return False, "wrong_event_action"
        if type(event["sender"]["id"]) is not int or type(issue["user"]["id"]) is not int or event["sender"]["id"] != OWNER or issue["user"]["id"] != OWNER:
            return False, "wrong_actor"
        if type(issue["number"]) is not int or issue["number"] < 1:
            return False, "invalid_issue"
        if issue["title"] != expected_title(day) or issue.get("body") != BODY:
            return False, "wrong_signal"
        created = parse_stamp(issue["created_at"])
        if not window(created, day) or not approved_at <= created <= now:
            return False, "signal_outside_window"
        return True, "signal_clear"
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return False, "invalid_signal_or_policy"

def check_ledger(now, event, context, policy, ledger, run_id, lock_verified):
    """Call inside the shared lock, before any account request or odds call."""
    ok, reason = check_signal(now, event, context, policy)
    if not ok:
        return ok, reason
    if lock_verified is not True:
        return False, "shared_lock_unverified"
    try:
        if ledger.get("status") != "conservative_pilot_verified" or ledger.get("baseline_reserved") != 24:
            return False, "ledger_audit_pending"
        total, seen = validate(ledger, START)
        baseline_ids = set(policy["baseline_run_ids"])
        if not baseline_ids.issubset(seen):
            return False, "approved_baseline_reservation_missing"
        extra_days = set()
        for row in ledger["reservations"]:
            stamp = parse_stamp(row["reserved_at"])
            if row["run_id"] not in baseline_ids:
                day = stamp.astimezone(ZONE).date().isoformat()
                if day not in policy["slots"] or day in extra_days or not window(stamp, stamp.astimezone(ZONE).date()):
                    return False, "unapproved_additional_reservation"
                extra_days.add(day)
        if total < policy["baseline_total"] or total + 2 > policy["baseline_total"] + policy["max_additional_reserved"]:
            return False, "event_budget_exhausted_or_changed"
        # reserve is pure: validate daily cap, duplicate run ID, timezone and 30 cap.
        # The real reservation MUST subsequently be CAS-persisted by the existing ledger store.
        reserve(ledger, START, run_id, now)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as err:
        return False, "ledger_rejected:" + (str(err) if isinstance(err, ValueError) else "invalid")
    return True, "event_ledger_clear"
