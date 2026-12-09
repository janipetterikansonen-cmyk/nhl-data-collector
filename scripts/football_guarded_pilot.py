import os
import json
from datetime import datetime
from pathlib import Path
import requests
from football_account_probe import parse_account
from football_quota_guard import decide, cycle, ZONE, LIMIT
from football_quota_ledger import validate
from football_ledger_store import LEDGER

def preflight():
    ledger = json.loads(Path(LEDGER).read_text())
    if ledger.get("status") != "verified":
        return False, "ledger_audit_pending"
    key = os.environ["ODDSPAPI_API_KEY"]
    if not key:
        return False, "missing_key"
    response = requests.get("https://api.oddspapi.io/v4/account",
                            params={"apiKey":key}, timeout=30, allow_redirects=False)
    if response.status_code != 200:
        return False, "account_http_failure"
    account = parse_account(response.json())
    observed = datetime.now(ZONE)
    if account["request_limit"] != LIMIT:
        return False, "unexpected_limit"
    start, _ = cycle(observed.date())
    total, _ = validate(ledger,start)
    return decide(datetime.now(ZONE),account["request_count"],observed,total,start,
                  reset_confirmed=ledger.get("reset_confirmed") is True)

def main():
    try:
        eligible, reason = preflight()
    except Exception as exc:
        eligible, reason = False, type(exc).__name__
    report = {"budget_eligible":eligible,"allowed":False,
              "reason":reason if not eligible else "live_activation_pending",
              "odds_requests":0}
    Path("football-pilot-report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
    # No live invocation until reservation persistence is integration-tested.
    raise SystemExit(1)

if __name__ == "__main__":
    main()
