import os
import time
import math
from collections import Counter
import json
from datetime import datetime, timezone
from pathlib import Path
import requests
from football_snapshot_archive import save_snapshot

def utc():
    return datetime.now(timezone.utc).isoformat()

def discover():
    key = os.environ.get("ODDSPAPI_API_KEY")
    if not key: raise SystemExit("CREDENTIAL_MISSING")
    report = {"mode":"league_discovery","started_utc":utc()}
    try:
        response = requests.get("https://api.oddspapi.io/v4/tournaments", params={"apiKey":key,"sportId":10,"language":"en"}, timeout=90)
        report["http_status"] = response.status_code
        if response.status_code == 200:
            data = response.json()
            if not isinstance(data,list): raise ValueError("unexpected_schema")
            targets = {"england":{"premierleague","championship","eflchampionship"},"spain":{"laliga","laligaea sports".replace(" ","")},"italy":{"seriea"},"germany":{"bundesliga"},"france":{"ligue1","ligue1mcdonalds"}}
            def norm(v): return "".join(c for c in str(v).lower() if c.isalnum())
            report["matches"] = [{k:f.get(k) for k in ("tournamentId","tournamentName","tournamentSlug","categoryName","categorySlug","futureFixtures","upcomingFixtures")} for f in data if isinstance(f,dict) and norm(f.get("categorySlug")) in targets and (norm(f.get("tournamentName")) in targets[norm(f.get("categorySlug"))] or norm(f.get("tournamentSlug")) in targets[norm(f.get("categorySlug"))])]
            report["total_tournaments"] = len(data)
        else: report["retry_after"] = response.headers.get("Retry-After")
    except Exception as exc: report["error"] = type(exc).__name__
    report["finished_utc"] = utc()
    Path("football-pilot-report.json").write_text(json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
    if report.get("http_status") != 200 or "error" in report: raise SystemExit(1)

def main(archive_root=None, before_request=None):
    key = os.environ.get("ODDSPAPI_API_KEY")
    if not key:
        raise SystemExit("CREDENTIAL_MISSING")
    report = {"started_utc": utc(), "status": "diagnostic_only", "requests": []}
    config = json.loads(Path(__file__).with_name("football_pilot_leagues.json").read_text())
    ids = {l["name"]: l["candidate_tournament_id"] for l in config["leagues"] if l["verified"] is True}
    groups = [[ids[n] for n in names] for names in (("Premier League","Championship","La Liga"),("Serie A","Bundesliga","Ligue 1"))]
    if len(set(sum(groups, []))) != 6: raise SystemExit("INVALID_CONFIG")
    bookmaker = "pinnacle"
    for group_number, group in enumerate(groups, 1):
        item = {"bookmaker": bookmaker, "tournament_ids": group, "request_started_utc": utc()}
        try:
            # Event-only callback is evaluated before EACH odds request. Never retry.
            if before_request is not None and before_request() is not True:
                raise RuntimeError("event_request_gate_closed")
            response = requests.get(
                "https://api.oddspapi.io/v4/odds-by-tournaments",
                params={"apiKey": key, "tournamentIds": ",".join(map(str,group)),
                        "bookmaker": bookmaker, "language": "en", "verbosity": 3},
                timeout=90)
            item["http_status"] = response.status_code
            item["response_received_utc"] = utc()
            if response.status_code == 200:
                if archive_root is not None:
                    run_id = os.environ["GITHUB_RUN_ID"] + "-" + os.environ["GITHUB_RUN_ATTEMPT"]
                    item["snapshot"] = save_snapshot(archive_root, run_id, group_number, item["response_received_utc"], response.content)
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
                    item["league_counts"] = {str(t): {"returned":0,"accepted":0} for t in group}
                    item["quality_audit"] = {"accepted":0,"rejected":0,"reasons":{},"margin_ranges":{}}
                    reasons = Counter()
                    details = Counter()
                    classes = Counter()
                    league_classes = {str(t): Counter() for t in group}
                    margins = {"101": [], "1010": []}
                    def parse_time(v):
                        t = datetime.fromisoformat(v.replace("Z","+00:00"))
                        if t.tzinfo is None: raise ValueError("timezone missing")
                        return t
                    received = parse_time(item["response_received_utc"])
                    seen = set()
                    for f in data:
                        tid = "unknown"
                        valid_1x2 = False
                        stage = "tournamentId"
                        try:
                            tid = str(f["tournamentId"])
                            if tid in item["league_counts"]: item["league_counts"][tid]["returned"] += 1
                            stage = "fixtureId"
                            fid = f["fixtureId"]
                            if not fid or fid in seen: raise ValueError("missing_or_duplicate_fixture")
                            seen.add(fid)
                            if str(f["tournamentId"]) not in set(map(str,group)): raise ValueError("wrong_tournament")
                            stage = "startTime"
                            kickoff = parse_time(f["startTime"])
                            if kickoff <= received or f.get("trueStartTime"): raise ValueError("not_prematch")
                            stage = "bookmakerOdds.pinnacle"
                            book = f["bookmakerOdds"]["pinnacle"]
                            if book.get("bookmakerIsActive") is not True or book.get("suspended") is not False: raise ValueError("inactive_book")
                            local = {}
                            for mid, ids in (("101", ("101","102","103")), ("1010", ("1010","1011"))):
                                stage = f"market.{mid}"
                                market = book["markets"][mid]
                                if market.get("marketActive") is not True: raise ValueError("inactive_market")
                                prices = []
                                for oid in ids:
                                    stage = f"market.{mid}.outcome.{oid}.players.0"
                                    leaf = market["outcomes"][oid]["players"]["0"]
                                    if leaf.get("active") is not True: raise ValueError("inactive_outcome")
                                    stage = f"market.{mid}.outcome.{oid}.price"
                                    price = leaf["price"]
                                    if isinstance(price,bool) or not isinstance(price,(int,float)) or not math.isfinite(price) or price <= 1: raise ValueError("invalid_price")
                                    for field in ("changedAt","bookmakerChangedAt"):
                                        stage = f"market.{mid}.outcome.{oid}.{field}"
                                        if parse_time(leaf[field]) > received: raise ValueError("future_timestamp")
                                    prices.append(price)
                                stage = f"market.{mid}.normalization"
                                inv = [1/p for p in prices]
                                total = sum(inv)
                                fair = [v/total for v in inv]
                                if not math.isclose(sum(fair),1,abs_tol=1e-12): raise ValueError("normalization_error")
                                local[mid] = total-1
                                if mid == "101": valid_1x2 = True
                            for mid, margin in local.items(): margins[mid].append(margin)
                            item["quality_audit"]["accepted"] += 1
                            item["league_counts"][tid]["accepted"] += 1
                            classes["A"] += 1
                            league_classes[tid]["A"] += 1
                        except (KeyError, TypeError, ValueError, AttributeError) as exc:
                            reasons[str(exc) if isinstance(exc,ValueError) and str(exc) in ("missing_or_duplicate_fixture","wrong_tournament","not_prematch","inactive_book","inactive_market","inactive_outcome","invalid_price","future_timestamp","normalization_error") else "missing_or_invalid_field"] += 1
                            details[(tid if tid in item["league_counts"] else "unknown", stage, type(exc).__name__)] += 1
                            item["quality_audit"]["rejected"] += 1
                            cls = "B" if valid_1x2 else "C"
                            classes[cls] += 1
                            if tid in league_classes: league_classes[tid][cls] += 1
                    item["quality_audit"]["reasons"] = dict(reasons)
                    item["quality_audit"]["classes"] = {k: classes[k] for k in ("A","B","C")}
                    item["quality_audit"]["league_classes"] = {t: {k: v[k] for k in ("A","B","C")} for t,v in league_classes.items()}
                    item["quality_audit"]["rejection_details"] = [{"tournament_id":t,"stage":stage,"exception_type":kind,"count":n} for (t,stage,kind),n in sorted(details.items())]
                    item["quality_audit"]["margin_ranges"] = {k: {"min":min(v),"max":max(v),"mean":sum(v)/len(v)} for k,v in margins.items() if v}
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
        if item.get("http_status") != 200 or "error" in item or not item.get("league_counts"):
            break
        if group != groups[-1]: time.sleep(3)
    report["finished_utc"] = utc()
    Path("football-pilot-report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    if len(report["requests"]) != 2 or any(x.get("http_status") != 200 or "error" in x for x in report["requests"]):
        raise SystemExit(1)

if __name__ == "__main__":
    main()
