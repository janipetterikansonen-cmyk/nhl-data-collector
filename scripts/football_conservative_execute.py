"""Explicit bounded pilot; invoke only inside the verified shared lock."""
import json
import os
from pathlib import Path
from datetime import datetime
import requests
from football_account_probe import parse_account
from football_conservative_policy import eligible, START
from football_quota_guard import ZONE
from football_quota_ledger import validate
from football_repeat_candidate import admit_repeat
from football_event_admission import check_ledger
from football_ledger_store import LEDGER, persist_reservation
from football_guarded_pilot import priority_check, account_continuity
from football_oddspapi_pilot import main as collect

def observe():
    response = requests.get("https://api.oddspapi.io/v4/account",
        params={"apiKey":os.environ["ODDSPAPI_API_KEY"]},timeout=30,allow_redirects=False)
    if response.status_code != 200:
        raise RuntimeError("account_http_failure")
    return parse_account(response.json()), datetime.now(ZONE)

def execute_conservative(activate=False, archive_root=None, approved=False, lock_verified=False, verify_owner=None, event_gate=None):
    if activate is not True or approved is not True or lock_verified is not True:
        return False,"approval_or_lock_missing"
    ledger=json.loads(Path(LEDGER).read_text())
    if ledger.get("status") != "conservative_pilot_verified" or ledger.get("baseline_reserved") != 24:
        return False,"ledger_audit_pending"
    total,_=validate(ledger,START)
    rid=os.environ["GITHUB_RUN_ID"]+"-"+os.environ["GITHUB_RUN_ATTEMPT"]
    # An event uses its own explicit policy, never the expired repeat-slot policy.
    if event_gate is not None:
        event, context, policy = event_gate
        allowed, reason = check_ledger(datetime.now(ZONE), event, context, policy, ledger, rid,
            lock_verified and callable(verify_owner) and verify_owner() is True)
        if not allowed:
            return False, reason
    # Retain exact old behavior for non-event runs.
    elif total != 24:
        allowed, reason = admit_repeat(datetime.now(ZONE), ledger, approved, lock_verified)
        if not allowed:
            return False, reason
    floor=ledger.get("account_floor",91)
    if type(floor) is not int or floor < 91:
        return False,"invalid_account_floor"
    allowed,reason=priority_check()
    if not allowed:
        return False,reason
    before,stamp=observe()
    allowed,reason=eligible(datetime.now(ZONE),stamp,before,total,floor,lock_verified,approved)
    if not allowed:
        return False,reason
    if event_gate is not None:
        allowed, reason = check_ledger(datetime.now(ZONE), event, context, policy, ledger, rid,
            lock_verified and callable(verify_owner) and verify_owner() is True)
        if not allowed:
            return False, reason
    persist_reservation(START,rid,datetime.now(ZONE),total)
    after,stamp=observe()
    if not account_continuity(before,after) or after["request_count"] != before["request_count"]:
        return False,"account_continuity_unverified"
    allowed,reason=eligible(datetime.now(ZONE),stamp,after,total,before["request_count"],lock_verified,approved)
    if not allowed:
        return False,reason
    allowed,reason=priority_check()
    if not allowed:
        return False,reason
    if not callable(verify_owner) or verify_owner() is not True:
        raise RuntimeError('shared_lock_owner_unverified')
    if event_gate is not None:
        # Original in-memory ledger is the pre-reservation snapshot. The existing
        # storage function has verified the CAS-persisted reservation on remote.
        allowed, reason = check_ledger(datetime.now(ZONE), event, context, policy, ledger, rid, True)
        if not allowed:
            return False, reason
        def before_request():
            allowed, _ = check_ledger(datetime.now(ZONE), event, context, policy, ledger, rid,
                callable(verify_owner) and verify_owner() is True)
            if not allowed:
                return False
            allowed, _ = priority_check()
            # Recheck after the priority read; the window may have closed meanwhile.
            return allowed and check_ledger(datetime.now(ZONE), event, context, policy, ledger, rid,
                callable(verify_owner) and verify_owner() is True)[0]
        collect(archive_root=archive_root, before_request=before_request)
    else:
        collect(archive_root=archive_root)
    return True,"collected"
