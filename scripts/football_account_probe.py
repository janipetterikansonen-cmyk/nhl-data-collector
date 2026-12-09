import os
import json
from datetime import datetime, timezone
from pathlib import Path
import requests

def parse_account(data):
    sid = data["current_subscription_id"]
    if not isinstance(sid, str) or not sid:
        raise ValueError("missing_subscription")
    matches = [s for s in data["subscriptions"] if s["subscription_id"] == sid and s["is_active"] is True]
    if len(matches) != 1:
        raise ValueError("ambiguous_subscription")
    s = matches[0]
    limit, used = s["request_limit"], s["request_count"]
    if type(limit) is not int or type(used) is not int or not 0 <= used <= limit or limit <= 0:
        raise ValueError("invalid_quota")
    def timestamp(name):
        value = s.get(name)
        if value is None:
            return None
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            raise ValueError("missing_timezone")
        return dt.astimezone(timezone.utc).isoformat()
    return {"request_limit":limit,"request_count":used,"remaining":limit-used,
            "valid_from":timestamp("valid_from"),"valid_until":timestamp("valid_until"),
            "last_request":timestamp("last_request"),"is_active":True}

def main():
    report = {"success":False}
    try:
        key = os.environ["ODDSPAPI_API_KEY"]
        if not key:
            raise ValueError("missing_key")
        response = requests.get("https://api.oddspapi.io/v4/account",
                                params={"apiKey":key},timeout=30,allow_redirects=False)
        report["http_status"] = response.status_code
        if response.status_code != 200:
            raise ValueError("http_failure")
        report.update(parse_account(response.json()))
        report["observed_at"] = datetime.now(timezone.utc).isoformat()
        report["success"] = True
    except Exception as exc:
        report["error_type"] = type(exc).__name__
    Path("football-account-report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
    if not report["success"]:
        raise SystemExit(1)

if __name__ == "__main__":
    main()
