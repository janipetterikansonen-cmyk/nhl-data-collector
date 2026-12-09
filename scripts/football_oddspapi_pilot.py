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
                def shape(obj, depth=0):
                    if depth >= 7:
                        return type(obj).__name__
                    if isinstance(obj, dict):
                        return {str(k): shape(v, depth+1) for k,v in list(obj.items())[:12]}
                    if isinstance(obj, list):
                        return [shape(obj[0], depth+1)] if obj else []
                    return type(obj).__name__
                if isinstance(data, list) and data:
                    item["odds_schema"] = shape(data[0].get("bookmakerOdds", {}))
                    item["fixture_count_with_odds"] = sum(bool(v.get("bookmakerOdds")) for v in data if isinstance(v, dict))
                    item["target_market_audit"] = {}
                    for mid, expected in (("101", {"101","102","103"}), ("1010", {"1010","1011"})):
                        audit = {"present":0,"active":0,"expected_outcomes_present":0,"leaf_shapes":{},"prematch_fixture_count":0}
                        for f in data:
                            if not isinstance(f, dict): continue
                            book = f.get("bookmakerOdds", {}).get("pinnacle", {})
                            market = book.get("markets", {}).get(mid)
                            if not isinstance(market, dict): continue
                            audit["present"] += 1
                            if market.get("marketActive") is True and book.get("bookmakerIsActive") is True and book.get("suspended") is False:
                                audit["active"] += 1
                            outcomes = market.get("outcomes", {})
                            if expected.issubset(outcomes): audit["expected_outcomes_present"] += 1
                            try:
                                if datetime.fromisoformat(f["startTime"].replace("Z","+00:00")) > datetime.fromisoformat(item["response_received_utc"]):
                                    audit["prematch_fixture_count"] += 1
                            except (KeyError, ValueError, TypeError): pass
                            for oid in expected:
                                leaf = outcomes.get(oid, {}).get("players", {}).get("0", {})
                                if oid not in audit["leaf_shapes"] and leaf:
                                    audit["leaf_shapes"][oid] = shape(leaf)
                        item["target_market_audit"][mid] = audit
                    item["market_key_counts"] = {}
                    def inspect(obj):
                        if isinstance(obj, dict):
                            for k,v in obj.items():
                                if str(k) in ("101", "1010"):
                                    item["market_key_counts"][str(k)] = item["market_key_counts"].get(str(k), 0) + 1
                                inspect(v)
                        elif isinstance(obj, list):
                            for v in obj:
                                inspect(v)
                    for fixture in data:
                        if isinstance(fixture, dict):
                            inspect(fixture.get("bookmakerOdds", {}))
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
