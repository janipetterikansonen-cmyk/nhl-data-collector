import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from datetime import datetime, timezone

import numpy as np
import pandas as pd


EXPECTED = {
    "Maaliero",
    "M90",
    "OU50",
    "OU75",
    "OU100",
    "OU50_draw5"
}


def sha256(path):
    return hashlib.sha256(
        Path(path).read_bytes()
    ).hexdigest()


def lock(join_path, model_path, raw_path, report_path):
    joined = pd.read_csv(join_path, dtype={"fixture_id": str})
    models = pd.read_csv(model_path, dtype={"fixture_id": str})

    report = json.loads(Path(report_path).read_text())

    assert report["success"] is True
    assert report["http_status"] == 200
    assert report["bookmaker"] == "unibet"
    assert report["tournamentId"] == 234
    assert set(report["required_markets"]) == {153, 1526, 1530}
    assert Path(report["raw_file"]).resolve() == Path(raw_path).resolve()

    snapshot = pd.Timestamp(report["received_at"])
    assert snapshot.tzinfo is not None
    snapshot = snapshot.tz_convert("UTC")

    assert not joined.fixture_id.duplicated().any()
    assert not models.duplicated(["fixture_id", "model"]).any()
    assert set(joined.fixture_id) == set(models.fixture_id)
    assert len(models) == len(joined) * 6

    assert models.error_1x2.max() < 1e-6
    assert models.error_ou.max() < 1e-6

    version = subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        text=True
    ).strip()

    hashes = {
        "raw": sha256(raw_path),
        "report": sha256(report_path),
        "joined": sha256(join_path),
        "models": sha256(model_path),
        "grids": sha256(model_path + ".npz"),
        "model_code": sha256("nhl_models762.py"),
        "join_code": sha256("nhl_join.py"),
        "lock_code": sha256("nhl_lock.py")
    }

    folder = Path("data/pilot_locks")
    folder.mkdir(parents=True, exist_ok=True)

    existing = list(folder.glob("*.json"))

    limit = 5
    count = len(existing)
    added = 0

    with np.load(model_path + ".npz", allow_pickle=False) as z:
        grids = z["grids"]
        ids = z["fixture_id"].astype(str)
        names = z["model"].astype(str)

        assert grids.shape == (len(models), 25, 25)
        assert np.isfinite(grids).all()
        assert (grids >= 0).all()
        assert np.allclose(
            grids.sum(axis=(1, 2)),
            1,
            atol=1e-10,
            rtol=0
        )

        pairs = list(zip(ids, names))
        assert len(set(pairs)) == len(models)

        for _, row in joined.sort_values(
            ["start_utc", "fixture_id"]
        ).iterrows():

            if count >= limit:
                break

            fixture = str(row.fixture_id)

            if not re.fullmatch(r"[A-Za-z0-9_-]+", fixture):
                raise ValueError("Invalid fixture ID")

            destination = folder / f"{fixture}.json"

            if destination.exists():
                print("ALREADY_LOCKED:", fixture)
                continue

            start = pd.Timestamp(row.start_utc)
            observed = pd.Timestamp(row.snapshot_utc)

            assert start.tzinfo is not None
            assert observed.tzinfo is not None
            assert observed == snapshot

            now = pd.Timestamp(
                datetime.now(timezone.utc)
            )

            if not snapshot <= now < start:
                print("NOT_ELIGIBLE:", fixture)
                continue

            if (now - snapshot).total_seconds() > 900:
                print("SNAPSHOT_TOO_OLD:", fixture)
                continue

            m = models[models.fixture_id == fixture]
            assert set(m.model) == EXPECTED

            predictions = {}
            g = np.arange(25)
            diff = g[:, None] - g
            total = g[:, None] + g

            for name in sorted(EXPECTED):
                indexes = np.where(
                    (ids == fixture) & (names == name)
                )[0]

                assert len(indexes) == 1

                grid = grids[indexes[0]]
                result = m[m.model == name].iloc[0]

                p = np.array([
                    grid[diff > 0].sum(),
                    grid[diff == 0].sum(),
                    grid[diff < 0].sum(),
                    grid[total >= 6].sum(),
                    grid[total >= 7].sum()
                ])

                expected = result[
                    ["p1", "px", "p2", "over55", "over65"]
                ].to_numpy(dtype=float)

                assert np.allclose(
                    p, expected,
                    atol=1e-10,
                    rtol=0
                )

                predictions[name] = {
                    "summary": json.loads(result.to_json()),
                    "grid": grid.tolist()
                }

            record = {
                "schema_version": 1,
                "study": "NHL_762_PILOT",
                "status": "pilot_not_in_main_study",
                "fixture_id": fixture,
                "start_utc": start.isoformat(),
                "snapshot_utc": snapshot.isoformat(),
                "prepared_at_utc": now.isoformat(),
                "git_revision": version,
                "source_hashes": hashes,
                "source_files": {
                    "raw": raw_path,
                    "report": report_path,
                    "joined": join_path,
                    "models": model_path
                },
                "inputs": json.loads(row.to_json()),
                "predictions": predictions
            }

            payload = json.dumps(
                record,
                sort_keys=True,
                ensure_ascii=False,
                allow_nan=False,
                separators=(",", ":")
            )

            record["record_sha256"] = hashlib.sha256(
                payload.encode("utf-8")
            ).hexdigest()

            with destination.open(
                "x", encoding="utf-8"
            ) as f:
                json.dump(
                    record,
                    f,
                    ensure_ascii=False,
                    allow_nan=False
                )

            count += 1
            added += 1

            print("PILOT_RECORD_CREATED:", fixture)

    print("New pilot records:", added)
    print("Pilot records:", count, "/", limit)
    print("MAIN_STUDY_COUNT: 0")
    print("PILOT_LOCK_PREPARATION_OK")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("joined")
    p.add_argument("models")
    p.add_argument("raw")
    p.add_argument("report")
    a = p.parse_args()

    lock(a.joined, a.models, a.raw, a.report)
