import argparse
import json
import pandas as pd
from pathlib import Path


def join(history, raw, snapshot):
    cutoff = pd.Timestamp(snapshot)

    if cutoff.tzinfo is None:
        raise ValueError("Snapshot timezone missing")

    cutoff = cutoff.tz_convert("UTC")

    d = pd.read_csv(
        history,
        usecols=[
            "gameId", "gameDate", "team",
            "opposingTeam", "situation",
            "playoffGame", "xGoalsFor",
            "xGoalsAgainst"
        ]
    )

    d = d[
        (d.situation == "all") &
        (d.playoffGame == 0)
    ].copy()

    assert not d.duplicated(["gameId", "team"]).any()
    assert d.groupby("gameId").size().eq(2).all()
    assert d[["xGoalsFor", "xGoalsAgainst"]].notna().all().all()
    assert (d[["xGoalsFor", "xGoalsAgainst"]] >= 0).all().all()

    d = d[
        d.gameDate < int(cutoff.strftime("%Y%m%d"))
    ].sort_values(["gameDate", "gameId"])

    aliases = {
        "TB": "TBL",
        "NJ": "NJD",
        "SJ": "SJS",
        "LA": "LAK",
        "MON": "MTL"
    }

    rows = []
    rejects = []

    fixtures = json.loads(Path(raw).read_text())

    if not isinstance(fixtures, list):
        fixtures = fixtures["data"]

    assert len({
        f["fixtureId"] for f in fixtures
    }) == len(fixtures)

    for f in fixtures:
        try:
            start = pd.Timestamp(f["startTime"])

            assert f["sportId"] == 15
            assert f["tournamentId"] == 234
            assert f["statusName"] == "Pre-Game"
            assert f["trueStartTime"] is None
            assert start > cutoff

            h, a = [
                aliases.get(f[k], f[k])
                for k in [
                    "participant1Abbr",
                    "participant2Abbr"
                ]
            ]

            H, A = [
                d[d.team == t].tail(30)
                for t in [h, a]
            ]

            assert len(H) == len(A) == 30, "Insufficient history"

            b = f["bookmakerOdds"]["unibet"]

            assert b["bookmakerIsActive"]
            assert not b["suspended"]

            r = dict(
                fixture_id=f["fixtureId"],
                home=h,
                away=a,
                start_utc=start.tz_convert("UTC").isoformat(),
                snapshot_utc=cutoff.isoformat(),
                home_n=len(H),
                away_n=len(A),
                home_last=int(H.gameDate.max()),
                away_last=int(A.gameDate.max()),
                home_xg=H.xGoalsFor.mean(),
                home_xga=H.xGoalsAgainst.mean(),
                away_xg=A.xGoalsFor.mean(),
                away_xga=A.xGoalsAgainst.mean(),
                home_ids=";".join(H.gameId.astype(str)),
                away_ids=";".join(A.gameId.astype(str))
            )

            r["lambda_home"] = (
                r["home_xg"] + r["away_xga"]
            ) / 2

            r["lambda_away"] = (
                r["away_xg"] + r["home_xga"]
            ) / 2

            required = [
                ("153", "153", "1"),
                ("153", "154", "X"),
                ("153", "155", "2"),
                ("1526", "1526", "O55"),
                ("1526", "1527", "U55"),
                ("1530", "1530", "O65"),
                ("1530", "1531", "U65")
            ]

            for m, o, k in required:
                market = b["markets"][m]
                q = market["outcomes"][o]["players"]["0"]

                assert market["marketActive"]
                assert q["active"]
                assert float(q["price"]) > 1

                for field in [
                    "changedAt",
                    "bookmakerChangedAt"
                ]:
                    timestamp = pd.Timestamp(q[field])
                    assert pd.notna(timestamp)
                    assert timestamp <= cutoff
                    r[k + "_" + field] = q[field]

                r[k] = float(q["price"])

            r["status"] = "technical_test_not_locked"
            rows.append(r)

        except (AssertionError, KeyError, ValueError, TypeError) as e:
            rejects.append({
                "fixture_id": f.get("fixtureId"),
                "reason": repr(e)
            })

    return pd.DataFrame(rows), rejects


if __name__ == "__main__":
    p = argparse.ArgumentParser()

    p.add_argument("history")
    p.add_argument("raw")
    p.add_argument("snapshot")
    p.add_argument("output")

    a = p.parse_args()

    d, rejects = join(
        a.history,
        a.raw,
        a.snapshot
    )

    d.to_csv(a.output, index=False)

    Path(a.output + ".rejects.json").write_text(
        json.dumps(rejects, indent=2),
        encoding="utf-8"
    )

    print("Accepted:", len(d))
    print("Rejected:", len(rejects))

    if not d.empty:
        print(
            d[[
                "home", "away",
                "home_last", "away_last",
                "lambda_home", "lambda_away"
            ]].round(3).to_string(index=False)
        )

        print("NHL_JOIN_OK")

    else:
        print("NO_VALID_FIXTURES")
