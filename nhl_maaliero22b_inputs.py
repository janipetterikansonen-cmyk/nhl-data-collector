"""Read verified pregame odds from Research Merge; never creates locks."""
import csv
import hashlib
import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

REQUIRED = {("153", "153"), ("153", "154"), ("153", "155"),
            ("1526", "1526"), ("1526", "1527"),
            ("1530", "1530"), ("1530", "1531")}

def dt(value):
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("Missing timezone")
    return t.astimezone(timezone.utc)

def snapshots(root=Path("data/research"), now=None):
    now = now or datetime.now(timezone.utc)
    raw = (root / "latest.csv").read_bytes()
    quality = json.loads((root / "quality.json").read_text())
    if hashlib.sha256(raw).hexdigest() != quality["csv_sha256"]:
        raise ValueError("Research CSV hash mismatch")
    import io
    groups = defaultdict(list)
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8"))):
        groups[row["fixture_id"], row["observation_utc"]].append(row)
    latest = {}
    for (fid, observed), rows in groups.items():
        if len(rows) != 7:
            continue
        prices = {}
        try:
            r = rows[0]
            start = dt(r["start_utc"])
            received = dt(r["response_received_utc"])
            requested = dt(r["request_started_utc"])
            if not requested <= received <= now < start:
                continue
            keys = ("home","away","start_utc","response_received_utc",
                    "request_started_utc","raw_sha256","report_sha256")
            for q in rows:
                if q["bookmaker"] != "unibet" or q["receipt_status"] != "verified":
                    raise ValueError("Unverified receipt")
                if any(q[k] != r[k] for k in keys):
                    raise ValueError("Inconsistent snapshot")
                k = q["market_id"], q["outcome_id"]
                p = float(q["price"])
                if k in prices or not math.isfinite(p) or p <= 1:
                    raise ValueError("Invalid price")
                prices[k] = p
            if set(prices) != REQUIRED:
                continue
            item = dict(fixture_id=fid, home=r["home"], away=r["away"],
                        start_utc=start.isoformat(), received_utc=received.isoformat(),
                        raw_sha256=r["raw_sha256"], report_sha256=r["report_sha256"],
                        odds={f"{m}:{o}":p for (m,o),p in prices.items()})
            if fid not in latest or received > dt(latest[fid]["received_utc"]):
                latest[fid] = item
        except (ValueError, KeyError, TypeError):
            continue
    return list(latest.values())

if __name__ == "__main__":
    print(json.dumps({"eligible_odds_snapshots": len(snapshots()),
                      "live_locks_created": 0}))
