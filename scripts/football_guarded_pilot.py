import os
import json
from datetime import datetime
from pathlib import Path
import requests
from football_account_probe import parse_account
from football_quota_guard import decide, cycle, ZONE, LIMIT

def preflight():
    key = os.environ["ODDSPAPI_API_KEY"]
    response = requests.get("https://api.oddspapi.io/v4/account",
                            params={"apiKey":key}, timeout=30, allow_redirects=False)
    if response.status_code != 200:
        return False, "account_http_failure"
    account = parse_account(response.json())
    observed = datetime.now(ZONE)
    if account["request_limit"] != LIMIT:
        return False, "unexpected_limit"
    # No durable atomic ledger is available yet. Never infer usage from total.
    return False, "durable_football_ledger_not_configured"

def main():
    try:
        allowed, reason = preflight()
    except Exception as exc:
        allowed, reason = False, type(exc).__name__
    report = {"allowed":allowed,"reason":reason,"odds_requests":0}
    Path("football-pilot-report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report))
    # Deliberately no live collector invocation until ledger reservation is implemented.
    raise SystemExit(1)

if __name__ == "__main__":
    main()
