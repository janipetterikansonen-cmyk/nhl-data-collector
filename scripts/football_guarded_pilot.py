import os
import json
from datetime import datetime
from pathlib import Path
import requests
from football_account_probe import parse_account
from football_quota_guard import decide, cycle, ZONE, LIMIT
from football_quota_ledger import validate
from football_ledger_store import LEDGER, persist_reservation
from football_oddspapi_pilot import main as collect

from football_nhl_state import nhl_state
from football_nhl_priority import admit

def priority_check():
    busy, verified = nhl_state(os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GH_TOKEN"))
    return admit(datetime.now(ZONE), busy, verified)

def account_continuity(before, after):
    if after['request_count'] < before['request_count']:
        return False
    return all(before.get(k)==after.get(k) for k in ('valid_from','valid_until'))

def preflight(observation=None):
    ledger = json.loads(Path(LEDGER).read_text())
    if ledger.get("status") != "verified":
        return False, "ledger_audit_pending", None, None
    key = os.environ["ODDSPAPI_API_KEY"]
    if not key:
        return False, "missing_key", None, None
    response = requests.get("https://api.oddspapi.io/v4/account",
                            params={"apiKey":key}, timeout=30, allow_redirects=False)
    if response.status_code != 200:
        return False, "account_http_failure", None, None
    account = parse_account(response.json())
    if observation is not None:
        observation.update(account)
    observed = datetime.now(ZONE)
    if account["request_limit"] != LIMIT:
        return False, "unexpected_limit", None, None
    start, _ = cycle(observed.date())
    total, _ = validate(ledger,start)
    allowed, reason = decide(datetime.now(ZONE),account["request_count"],observed,total,start,
                  reset_confirmed=ledger.get("reset_confirmed") is True)
    return allowed, reason, start, total

def execute(activate=False, archive_root=None):
    if activate:
        allowed, reason = priority_check()
        if not allowed:
            return False, reason
    observation = {}
    eligible, reason, start, total = preflight(observation)
    if not eligible:
        return False, reason
    if not activate:
        return False, "live_activation_pending"
    run_id = os.environ["GITHUB_RUN_ID"] + "-" + os.environ["GITHUB_RUN_ATTEMPT"]
    persist_reservation(start,run_id,datetime.now(ZONE),total)
    # Recheck shared balance after reservation, before the first odds call.
    key = os.environ["ODDSPAPI_API_KEY"]
    response = requests.get("https://api.oddspapi.io/v4/account",
                            params={"apiKey":key}, timeout=30, allow_redirects=False)
    if response.status_code != 200:
        return False, "post_reservation_account_failure"
    account = parse_account(response.json())
    if not observation or not account_continuity(observation,account):
        return False, "account_continuity_unverified"
    now = datetime.now(ZONE)
    if account["request_limit"] != LIMIT or cycle(now.date())[0] != start:
        return False, "post_reservation_cycle_or_limit_changed"
    allowed, reason = decide(now,account["request_count"],now,total,start,True)
    if not allowed:
        return False, reason
    allowed, reason = priority_check()
    if not allowed:
        return False, reason
    if archive_root is None:
        collect()
    else:
        collect(archive_root=archive_root)
    return True, "collected"

def main():
    # Activation remains explicitly disabled until audit and integration tests pass.
    try:
        allowed, reason = execute(activate=False)
    except Exception as exc:
        allowed, reason = False, type(exc).__name__
    Path("football-guard-report.json").write_text(json.dumps({"allowed":allowed,"reason":reason,"odds_requests":0},indent=2))
    print(json.dumps({"allowed":allowed,"reason":reason}))
    raise SystemExit(1)

if __name__ == "__main__":
    main()
