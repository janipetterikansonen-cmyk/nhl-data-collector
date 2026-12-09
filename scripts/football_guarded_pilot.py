import os
import json
from datetime import datetime
from pathlib import Path
import requests
from football_account_probe import parse_account
from football_quota_guard import decide, cycle, ZONE, LIMIT
from football_quota_ledger import validate
from football_ledger_store import persist_reservation, LEDGER
import football_oddspapi_pilot as pilot

def preflight():
    now = datetime.now(ZONE)
    start, _ = cycle(now.date())
    ledger = json.loads(Path(LEDGER).read_text())
    if ledger.get("status") != "verified_ready":
        return False, "ledger_not_verified"
    total, _ = validate(ledger,start)
    key = os.environ["ODDSPAPI_API_KEY"]
    response = requests.get("https://api.oddspapi.io/v4/account",
                            params={"apiKey":key}, timeout=30, allow_redirects=False)
    if response.status_code != 200:
        return False, "account_http_failure"
    account = parse_account(response.json())
    observed = datetime.now(ZONE)
    if account["request_limit"] != LIMIT:
        return False, "unexpected_limit"
    allowed, reason = decide(datetime.now(ZONE),account["request_count"],observed,
                             total,start,ledger.get("reset_confirmed") is True)
    if not allowed:
        return False, reason
    run_id = os.environ["GITHUB_RUN_ID"] + ":" + os.environ["GITHUB_RUN_ATTEMPT"]
    persist_reservation(start,run_id,datetime.now(ZONE),total)
    # Fail closed if reservation took too long or cycle changed.
    allowed, reason = decide(datetime.now(ZONE),account["request_count"],observed,
                             total,start,ledger.get("reset_confirmed") is True)
    return allowed, reason

def main():
    try:
        allowed, reason = preflight()
    except Exception as exc:
        allowed, reason = False, type(exc).__name__
    if not allowed:
        report = {"allowed":False,"reason":reason,"odds_requests":0}
        Path("football-pilot-report.json").write_text(json.dumps(report,indent=2))
        print(json.dumps(report))
        raise SystemExit(1)
    pilot.main()

if __name__ == "__main__":
    main()
