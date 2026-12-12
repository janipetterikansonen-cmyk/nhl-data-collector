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
from football_ledger_store import LEDGER, persist_reservation
from football_guarded_pilot import priority_check, account_continuity
from football_oddspapi_pilot import main as collect

def observe():
    response = requests.get("https://api.oddspapi.io/v4/account",
        params={"apiKey":os.environ["ODDSPAPI_API_KEY"]},timeout=30,allow_redirects=False)
    if response.status_code != 200:
        raise RuntimeError("account_http_failure")
    return parse_account(response.json()), datetime.now(ZONE)

def execute_conservative(activate=False, archive_root=None, approved=False, lock_verified=False):
    if activate is not True or approved is not True or lock_verified is not True:
        return False,"approval_or_lock_missing"
    ledger=json.loads(Path(LEDGER).read_text())
    if ledger.get("status") != "conservative_pilot_verified" or ledger.get("baseline_reserved") != 24:
        return False,"ledger_audit_pending"
    total,_=validate(ledger,START)
    allowed,reason=priority_check()
    if not allowed:
        return False,reason
    before,stamp=observe()
    allowed,reason=eligible(datetime.now(ZONE),stamp,before,total,91,lock_verified,approved)
    if not allowed:
        return False,reason
    rid=os.environ["GITHUB_RUN_ID"]+"-"+os.environ["GITHUB_RUN_ATTEMPT"]
    persist_reservation(START,rid,datetime.now(ZONE),total)
    after,stamp=observe()
    if not account_continuity(before,after):
        return False,"account_continuity_unverified"
    allowed,reason=eligible(datetime.now(ZONE),stamp,after,total,before["request_count"],lock_verified,approved)
    if not allowed:
        return False,reason
    allowed,reason=priority_check()
    if not allowed:
        return False,reason
    collect(archive_root=archive_root)
    return True,"collected"
