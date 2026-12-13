
import json
import hashlib
import time
from pathlib import Path
from datetime import datetime, timezone, timedelta
import requests

BASE = "https://api-web.nhle.com/v1"
OUT = Path("data/general_results")

ALIASES = {
    "TBL": "TB",
    "NJD": "NJ",
    "SJS": "SJ",
    "LAK": "LA",
    "MON": "MTL"
}


def norm(x):
    return ALIASES.get(x, x)


def utc(x):
    d = datetime.fromisoformat(x.replace("Z", "+00:00"))
    if d.tzinfo is None:
        raise ValueError("Missing timezone")
    return d.astimezone(timezone.utc)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def get(path):
    for attempt in range(6):
        time.sleep(1)

        try:
            r = requests.get(BASE + path, timeout=30)
        except (requests.Timeout, requests.ConnectionError):
            if attempt >= 2:
                raise
            time.sleep(2 ** attempt)
            continue

        if r.status_code == 429 and attempt < 5:
            delay = 5 * (2 ** attempt)

            try:
                delay = max(
                    delay,
                    float(r.headers.get("Retry-After", 0))
                )
            except ValueError:
                pass

            print(f"HTTP 429: retry in {delay}s")
            time.sleep(delay)
            continue

        r.raise_for_status()
        return r.json()


def regulation(d):
    require(
        d["gameType"] == 2 and d["gameState"] == "OFF",
        "Not official final"
    )

    last = d["periodDescriptor"]["periodType"]

    require(
        last in ("REG", "OT", "SO")
        and d["periodDescriptor"]["number"] >= 3,
        "Invalid final period"
    )

    h = d["homeTeam"]["abbrev"]
    a = d["awayTeam"]["abbrev"]

    periods = {i: [0, 0] for i in (1, 2, 3)}
    seen = set()

    for block in d["summary"]["scoring"]:
        p = block["periodDescriptor"]

        if p["periodType"] != "REG":
            continue

        n = p["number"]

        require(
            n in periods and n not in seen,
            "Invalid scoring period"
        )

        seen.add(n)

        for goal in block["goals"]:
            team = goal["teamAbbrev"]["default"]
            require(team in (h, a), "Unknown team")
            periods[n][int(team == a)] += 1

    x, y = map(sum, zip(*periods.values()))

    final = (
        d["homeTeam"]["score"],
        d["awayTeam"]["score"]
    )

    require(
        (last == "REG" and final == (x, y) and x != y)
        or (
            last in ("OT", "SO")
            and x == y
            and final in ((x + 1, y), (x, y + 1))
        ),
        "Final score mismatch"
    )

    return x, y, periods


def main():
    OUT.mkdir(parents=True, exist_ok=True)

    fixtures = {}
    conflicts = set()

    for path in sorted(Path("data").glob("NHL_raw_*.json")):

        report = path.with_name(
            path.name.replace("NHL_raw_", "NHL_report_")
        )

        p = json.loads(report.read_text())

        if not (
            p.get("success")
            and p.get("http_status") == 200
            and p.get("raw_file") == str(path)
        ):
            continue

        for f in json.loads(path.read_text()):

            if (
                f.get("sportId") != 15
                or f.get("tournamentId") != 234
            ):
                continue

            fid = f["fixtureId"]

            key = (
                norm(f["participant1Abbr"]),
                norm(f["participant2Abbr"]),
                utc(f["startTime"])
            )

            if fid in fixtures and fixtures[fid] != key:
                conflicts.add(fid)

            fixtures[fid] = key

    schedules = {}
    records = {}
    used = set()
    now = datetime.now(timezone.utc)
    previous = {}
    previous_file = OUT / "latest.json"

    if previous_file.exists():
        previous = json.loads(
            previous_file.read_text(encoding="utf-8")
        )

    for fid, (h, a, start) in sorted(fixtures.items()):

        row = {
            "fixture_id": fid,
            "home": h,
            "away": a,
            "start_utc": start.isoformat(),
            "status": "pending"
        }

        try:
            require(
                fid not in conflicts,
                "Conflicting fixture identity"
            )

            old = previous.get(fid, {})

            if old.get("status") == "verified":
                try:
                    d = old["official_payload"]
                    gid = old["nhl_game_id"]

                    payload = json.dumps(
                        d,
                        sort_keys=True,
                        separators=(",", ":"),
                        ensure_ascii=False
                    )

                    x, y, periods = regulation(d)

                    require(
                        d["id"] == gid
                        and gid not in used
                        and old["fixture_id"] == fid
                        and norm(d["homeTeam"]["abbrev"]) == h
                        and norm(d["awayTeam"]["abbrev"]) == a
                        and abs(
                            (utc(d["startTimeUTC"]) - start)
                            .total_seconds()
                        ) <= 10800
                        and old["home_60"] == x
                        and old["away_60"] == y
                        and old["source_sha256"]
                        == hashlib.sha256(
                            payload.encode()
                        ).hexdigest(),
                        "Cached result validation failed"
                    )

                    # Derive period scores from the validated payload, even on cache hits.
                    canonical_periods = {str(period): goals for period, goals in periods.items()}
                    if old.get("periods") != canonical_periods:
                        print(fid, "repaired_cached_periods")
                        old = {**old, "periods": canonical_periods}
                    records[fid] = old
                    used.add(gid)
                    print(fid, "cached_verified", x, y)
                    continue

                except (ValueError, KeyError, TypeError):
                    pass

            if start <= now:

                candidates = {}

                for offset in (-1, 0, 1):

                    day = (
                        start + timedelta(days=offset)
                    ).date().isoformat()

                    if day not in schedules:
                        schedules[day] = get(
                            "/score/" + day
                        )["games"]

                    for g in schedules[day]:

                        teams = (
                            norm(g["homeTeam"]["abbrev"]),
                            norm(g["awayTeam"]["abbrev"])
                        )

                        difference = abs(
                            (
                                utc(g["startTimeUTC"]) - start
                            ).total_seconds()
                        )

                        if (
                            g["gameType"] == 2
                            and teams == (h, a)
                            and difference <= 10800
                        ):
                            candidates[g["id"]] = g

                require(
                    len(candidates) == 1,
                    "No unique NHL match"
                )

                gid, game = next(iter(candidates.items()))

                require(
                    gid not in used,
                    "Duplicate NHL game"
                )

                used.add(gid)

                if game["gameState"] == "OFF":

                    endpoint = f"/gamecenter/{gid}/landing"
                    d = get(endpoint)

                    require(
                        d["id"] == gid
                        and (
                            norm(d["homeTeam"]["abbrev"]),
                            norm(d["awayTeam"]["abbrev"])
                        ) == (h, a),
                        "Identity mismatch"
                    )

                    require(
                        abs(
                            (
                                utc(d["startTimeUTC"]) - start
                            ).total_seconds()
                        ) <= 10800,
                        "Start mismatch"
                    )

                    x, y, periods = regulation(d)

                    payload = json.dumps(
                        d,
                        sort_keys=True,
                        separators=(",", ":"),
                        ensure_ascii=False
                    )

                    row.update(
                        status="verified",
                        nhl_game_id=gid,
                        home_60=x,
                        away_60=y,
                        periods=periods,
                        source=BASE + endpoint,
                        source_sha256=hashlib.sha256(
                            payload.encode()
                        ).hexdigest(),
                        official_payload=d,
                        checked_at_utc=datetime.now(
                            timezone.utc
                        ).isoformat()
                    )

        except (
            ValueError,
            KeyError,
            TypeError,
            requests.RequestException
        ) as e:

            row.update(
                status="error",
                reason=str(e)
            )

        records[fid] = row

        print(
            fid,
            row["status"],
            row.get("home_60"),
            row.get("away_60"),
            row.get("reason", "")
        )

    target = OUT / "latest.json"
    tmp = target.with_suffix(".tmp")

    tmp.write_text(
        json.dumps(
            records,
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    tmp.replace(target)

    print({
        status: sum(
            r["status"] == status
            for r in records.values()
        )
        for status in ("verified", "pending", "error")
    })

    if any(
        r["status"] == "error"
        for r in records.values()
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
