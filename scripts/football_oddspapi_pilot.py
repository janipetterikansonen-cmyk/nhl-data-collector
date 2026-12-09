import os
import json
from datetime import datetime, timezone
from pathlib import Path
import requests

def utc():
    return datetime.now(timezone.utc).isoformat()

def main():
    key = os.environ.get("ODDSPAPI_API_KEY")
    if not key:
        raise SystemExit("CREDENTIAL_MISSING")
    report = {"started_utc": utc(), "tournament_id": 17,
              "status": "diagnostic_only", "requests": []}
    for bookmaker in ("pinnacle",):
        item = {"bookmaker": bookmaker, "request_started_utc": utc()}
        try:
            response = requests.get(
                "https://api.oddspapi.io/v4/odds-by-tournaments",
                params={"apiKey": key, "tournamentIds": 17,
                        "bookmaker": bookmaker, "language": "en", "verbosity": 3},
                timeout=90)
            item["http_status"] = response.status_code
            item["response_received_utc"] = utc()
            if response.status_code == 200:
                data = response.json()
                item["response_type"] = type(data).__name__
                item["top_level_count"] = len(data) if isinstance(data, (list, dict)) else None
                item["top_level_keys"] = list(data)[:30] if isinstance(data, dict) else []
                item["first_record_keys"] = list(data[0]) if isinstance(data, list) and data and isinstance(data[0], dict) else []
            else:
                item["error"] = "HTTP_" + str(response.status_code)
                item["retry_after"] = response.headers.get("Retry-After")
        except Exception as exc:
            item["error"] = type(exc).__name__
        report["requests"].append(item)
        if item.get("http_status") in (401, 403, 429):
            break
    report["finished_utc"] = utc()
    Path("football-pilot-report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    if len(report["requests"]) != 1 or any(x.get("http_status") != 200 or "error" in x for x in report["requests"]):
        raise SystemExit(1)

if __name__ == "__main__":
    main()
