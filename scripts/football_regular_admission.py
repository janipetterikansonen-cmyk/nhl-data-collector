"""Next-cycle candidate. Pure checks only; no automatic rollover or activation."""
from datetime import date, datetime, time
import hashlib
import json
import re
from football_quota_guard import ZONE, LIMIT, FOOTBALL_LIMIT, BUFFER, decide
from football_quota_ledger import validate, reserve

START, END = date(2026, 12, 27), date(2027, 1, 27)
SLOTS = ("2026-12-30", "2027-01-02", "2027-01-06", "2027-01-09",
         "2027-01-13", "2027-01-16", "2027-01-20", "2027-01-23")
MAX_CREDITS = 16
WINDOW_START, WINDOW_END = time(12, 2), time(12, 15)
REPO = "janipetterikansonen-cmyk/nhl-data-collector"
OWNER = 355987350
BODY = "Approved bounded regular football collection trigger."
PREFIX = "Football approved regular collection "
POLICY_PATH = "data/football/regular-cycle-approval-2026-12-27.json"
OLD_LEDGER_SHA = "a5ef70b695782ceb31eb553e45914415261b8bbb"
OLD_VALID_FROM = "2026-11-27T20:57:41.215706+00:00"
OLD_ACCOUNT_FLOOR = 98

def stamp(raw):
    if not isinstance(raw, str):
        raise ValueError("invalid_timestamp")
    val = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if val.tzinfo is None or val.utcoffset() is None:
        raise ValueError("naive_timestamp")
    return val

def local(now):
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("naive_time")
    return now.astimezone(ZONE)

def in_window(now, day):
    now = local(now)
    return now.date() == day and WINDOW_START <= now.time() < WINDOW_END

def evidence_digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()

def reset_evidence_ok(evidence):
    """Conservative rollover proof; the evidence must be separately reviewed and approved."""
    try:
        if (evidence["source"] != "verified_unmetered_account_observation"
                or evidence["previous_ledger_blob_sha"] != OLD_LEDGER_SHA
                or evidence["previous_reserved"] != 28
                or evidence["previous_account_floor"] != OLD_ACCOUNT_FLOOR
                or evidence["old_valid_from"] != OLD_VALID_FROM
                or evidence["request_limit"] != LIMIT
                or evidence["valid_until"] is not None
                or evidence["football_new_cycle_history_verified_empty"] is not True):
            return False
        begin, observed = stamp(evidence["new_valid_from"]), stamp(evidence["observed_at"])
        count = evidence["request_count"]
        return (begin > stamp(OLD_VALID_FROM) and local(begin).date() == START
                and begin <= observed and START <= local(observed).date() < END
                and type(count) is int and 0 <= count < OLD_ACCOUNT_FLOOR)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return False

def policy_ok(policy):
    try:
        if (policy["approved"] is not True or policy["cycle_start"] != START.isoformat()
                or policy["expires_before"] != END.isoformat() or tuple(policy["slots"]) != SLOTS
                or type(policy["max_reserved"]) is not int or policy["max_reserved"] != MAX_CREDITS
                or policy["credits_per_slot"] != 2 or policy["football_cap"] != FOOTBALL_LIMIT
                or policy["account_limit"] != LIMIT or policy["nhl_daily_reserve"] != 6
                or policy["buffer"] != BUFFER or policy["require_shared_lock"] is not True
                or policy["require_nhl_priority"] is not True or policy["require_reset_proof"] is not True
                or policy["window"] != ["12:02", "12:15"]):
            return False
        proof = policy["reset_evidence"]
        if not reset_evidence_ok(proof) or policy["subscription_valid_from"] != proof["new_valid_from"]:
            return False
        approved = stamp(policy["approved_at"])
        return stamp(proof["observed_at"]) <= approved <= datetime.combine(date.fromisoformat(SLOTS[0]), WINDOW_START, ZONE)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return False

def check_signal(now, event, context, policy):
    try:
        if not policy_ok(policy):
            return False, "policy_disabled_or_unverified_reset"
        day = local(now).date()
        if day.isoformat() not in SLOTS or not in_window(now, day):
            return False, "outside_approved_slot"
        if (context["event_name"] != "issues" or context["ref"] != "refs/heads/main"
                or context["run_attempt"] != "1" or context["repository"] != REPO
                or event["repository"]["full_name"] != REPO or event["action"] != "opened"):
            return False, "wrong_event_ref_or_retry"
        issue = event["issue"]
        if ("pull_request" in issue or type(event["sender"]["id"]) is not int
                or type(issue["user"]["id"]) is not int or event["sender"]["id"] != OWNER
                or issue["user"]["id"] != OWNER or type(issue["number"]) is not int or issue["number"] < 1
                or issue["title"] != PREFIX+day.isoformat() or issue["body"] != BODY):
            return False, "wrong_signal_or_actor"
        created = stamp(issue["created_at"])
        if not in_window(created, day) or not stamp(policy["approved_at"]) <= created <= now:
            return False, "signal_outside_window"
        return True, "signal_clear"
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return False, "invalid_signal"

def initial_ledger(policy):
    """Return a reviewable proposal only; never write or reset a ledger."""
    if not policy_ok(policy):
        raise ValueError("unapproved_reset")
    proof = policy["reset_evidence"]
    return {"cycle_start": START.isoformat(), "baseline_reserved": 0, "reservations": [],
            "status": "verified", "reset_confirmed": True,
            "subscription_valid_from": proof["new_valid_from"],
            "reset_evidence_sha256": evidence_digest(proof),
            "account_floor": proof["request_count"]}

def ledger_state(ledger, policy):
    """Validate all reservations, explicit slots, issue IDs and monotone account floor."""
    if not policy_ok(policy):
        raise ValueError("unapproved_policy")
    expected = initial_ledger(policy)
    for k in ("cycle_start", "baseline_reserved", "status", "reset_confirmed",
              "subscription_valid_from", "reset_evidence_sha256"):
        if ledger.get(k) != expected[k] or type(ledger.get(k)) is not type(expected[k]):
            raise ValueError("unverified_ledger")
    total, ids = validate(ledger, START)
    if total > MAX_CREDITS or not isinstance(ledger["reservations"], list):
        raise ValueError("regular_budget_exceeded")
    days, issues = set(), set()
    floor = expected["account_floor"]
    previous_stamp = stamp(policy["reset_evidence"]["observed_at"])
    for entry in ledger["reservations"]:
        rid, number = entry["run_id"], entry["issue_number"]
        when = stamp(entry["reserved_at"])
        day = local(when).date()
        observed = entry["account_count"]
        if (not re.fullmatch(r"[1-9][0-9]*-1", rid) or day.isoformat() not in SLOTS
                or not in_window(when, day) or when <= previous_stamp
                or day in days or type(number) is not int or number < 1 or number in issues
                or type(observed) is not int or not floor <= observed <= LIMIT):
            raise ValueError("invalid_regular_reservation")
        previous_stamp, floor = when, observed
        days.add(day); issues.add(number)
    if type(ledger.get("account_floor")) is not int or ledger["account_floor"] != floor:
        raise ValueError("wrong_account_floor")
    return total, ids, days, issues

def check_before_reservation(now, event, context, policy, ledger, run_id, lock_verified):
    ok, reason = check_signal(now, event, context, policy)
    if not ok:
        return ok, reason
    if lock_verified is not True:
        return False, "shared_lock_unverified"
    try:
        total, ids, days, issues = ledger_state(ledger, policy)
        if not re.fullmatch(r"[1-9][0-9]*-1", run_id) or run_id in ids or event["issue"]["number"] in issues or local(now).date() in days:
            return False, "duplicate_or_invalid_run"
        if total + 2 > MAX_CREDITS:
            return False, "regular_budget_exhausted"
        reserve(ledger, START, run_id, now)
        return True, "ledger_clear"
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return False, "ledger_rejected"

def check_account(now, observed_at, account, ledger, policy):
    try:
        total, *_ = ledger_state(ledger, policy)
        if (account.get("valid_from") != policy["subscription_valid_from"]
                or account.get("valid_until") is not None or account.get("is_active") is not True
                or account.get("request_limit") != LIMIT or type(account.get("request_count")) is not int
                or account["request_count"] < ledger["account_floor"]):
            return False, "account_cycle_or_continuity_unverified"
        return decide(now, account["request_count"], observed_at, total, START, reset_confirmed=True)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return False, "account_or_ledger_invalid"

def proposed_reservation(now, event, context, policy, ledger, run_id, lock_verified, account, observed_at):
    ok, reason = check_before_reservation(now, event, context, policy, ledger, run_id, lock_verified)
    if not ok:
        raise ValueError(reason)
    ok, reason = check_account(now, observed_at, account, ledger, policy)
    if not ok:
        raise ValueError(reason)
    result = reserve(ledger, START, run_id, now)
    result["reservations"][-1].update(issue_number=event["issue"]["number"], account_count=account["request_count"])
    result["account_floor"] = account["request_count"]
    ledger_state(result, policy)
    return result
