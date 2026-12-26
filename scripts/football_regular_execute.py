"""Dependency-injected guarded executor. No API or Git I/O in this module."""
from football_regular_admission import (
    check_signal, check_before_reservation, check_account, proposed_reservation,
)

def run_regular(*, activate, event, context, policy, run_id, now, verify_owner,
                priority_check, read_ledger, observe, persist, collector, archive_root):
    """Reserve two before collecting; the relay supplies production callbacks only after lock acquisition."""
    if activate is not True:
        return False, "regular_disabled"
    ok, reason = check_signal(now(), event, context, policy)
    if not ok:
        return ok, reason
    if verify_owner() is not True:
        return False, "shared_lock_unverified"
    ledger = read_ledger()
    ok, reason = check_before_reservation(now(), event, context, policy, ledger, run_id, True)
    if not ok:
        return ok, reason
    ok, reason = priority_check()
    if ok is not True:
        return False, reason
    before, before_at = observe()
    ok, reason = check_account(now(), before_at, before, ledger, policy)
    if not ok:
        return ok, reason
    ok, reason = priority_check()
    if ok is not True:
        return False, reason
    if verify_owner() is not True:
        return False, "shared_lock_unverified"
    try:
        proposal = proposed_reservation(now(), event, context, policy, ledger, run_id,
                                       True, before, before_at)
    except ValueError as exc:
        return False, str(exc)
    # persist performs a fast-forward CAS and independent remote readback; no refund.
    if persist(ledger, proposal) is not True or read_ledger() != proposal:
        return False, "reservation_unverified"
    if verify_owner() is not True:
        return False, "shared_lock_unverified_after_reservation"
    ok, reason = priority_check()
    if ok is not True:
        return False, reason
    after, after_at = observe()
    if (after.get("request_count") != before.get("request_count")
            or after.get("valid_from") != before.get("valid_from")
            or after.get("valid_until") != before.get("valid_until")):
        return False, "account_changed_after_reservation"
    ok, reason = check_account(now(), after_at, after, ledger, policy)
    if not ok:
        return ok, reason
    calls = 0
    def before_request():
        nonlocal calls
        if calls >= 2 or not check_signal(now(), event, context, policy)[0]:
            return False
        if verify_owner() is not True or read_ledger() != proposal:
            return False
        if priority_check()[0] is not True:
            return False
        # Re-evaluate time and freshness after all remote checks, immediately
        # before the collector is permitted to send its metered request.
        if (verify_owner() is not True or not check_signal(now(), event, context, policy)[0]
                or not check_account(now(), after_at, after, ledger, policy)[0]):
            return False
        calls += 1
        return True
    collector(archive_root=archive_root, before_request=before_request)
    if calls != 2:
        raise RuntimeError("incomplete_regular_collection")
    return True, "collected"
