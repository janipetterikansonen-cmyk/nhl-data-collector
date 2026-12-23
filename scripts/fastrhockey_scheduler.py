"""Research-only daily dispatcher. A missed cron may use one scheduled results event.

No data APIs or credits. Do not retry dispatch after an uncertain outcome.
"""
import json
import os
import subprocess
import sys
import time
from datetime import datetime, time as clock, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

HELSINKI = ZoneInfo("Europe/Helsinki")
TARGET = clock(12, 17)
BRANCH = "audit/moneypuck-sog-20261216"
WORKFLOW = "fastrhockey-daily-pilot.yml"
REPO = "janipetterikansonen-cmyk/nhl-data-collector"
FALLBACK = "NHL Maaliero22B Results Pilot"
LIMIT = 100


def parsed(value):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("Missing timezone")
    return dt


def eligibility(name, payload, now):
    local = now.astimezone(HELSINKI)
    if name == "schedule":
        expected = "17 9 * * *" if local.strftime("%z") == "+0300" else "17 10 * * *"
        if payload.get("schedule") != expected:
            return "SKIP wrong seasonal cron"
        if local.time() < TARGET:
            return "SKIP before daily slot"
        return "ELIGIBLE primary schedule"
    if name == "workflow_run":
        run = payload.get("workflow_run", {})
        if (run.get("name") != FALLBACK or run.get("head_branch") != "main"
                or run.get("event") != "schedule" or run.get("conclusion") != "success"):
            return "SKIP unrelated or unsuccessful upstream run"
        if parsed(run["created_at"]).astimezone(HELSINKI).date() != local.date():
            return "SKIP previous-day upstream run"
        if local.time() < TARGET:
            return "SKIP fallback before daily slot"
        return "ELIGIBLE fallback after daily slot"
    if name == "workflow_dispatch":
        return "ELIGIBLE manual scheduler request"
    return "SKIP unsupported event"


def inspect_runs(runs, now):
    if not isinstance(runs, list):
        raise ValueError("Invalid run history")
    day = now.astimezone(HELSINKI).date()
    ids = set()
    daily_ids = set()
    active = False
    oldest = None
    for run in runs:
        rid = run["databaseId"]
        if type(rid) is not int or rid in ids:
            raise ValueError("Invalid or duplicate run ID")
        ids.add(rid)
        date = parsed(run["createdAt"]).astimezone(HELSINKI).date()
        if date > day:
            raise ValueError("Future run timestamp")
        oldest = date if oldest is None else min(date, oldest)
        if not isinstance(run["event"], str) or not isinstance(run["status"], str):
            raise ValueError("Malformed event/status")
        if run["status"] != "completed":
            active = True
        if date == day and run["event"] == "workflow_dispatch":
            daily_ids.add(rid)
    if len(runs) >= LIMIT and oldest == day and not daily_ids:
        raise ValueError("Same-day run history may be truncated")
    return ids, daily_ids, active


def should_dispatch(runs, now):
    ids, daily_ids, active = inspect_runs(runs, now)
    if daily_ids:
        return False, "SKIP daily dispatch already exists (including failed runs)"
    if active:
        return False, "HOLD existing research run is active"
    return True, "ELIGIBLE no daily dispatch and no active research run"


def command(args):
    return subprocess.run(["gh", *args], capture_output=True, text=True, timeout=30)


def history():
    p = command(["run", "list", "--repo", REPO, "--workflow", WORKFLOW,
                 "--branch", BRANCH, "--limit", str(LIMIT),
                 "--json", "databaseId,event,status,conclusion,createdAt"])
    if p.returncode:
        raise RuntimeError("Cannot verify daily run history")
    return json.loads(p.stdout)


def main():
    if os.environ.get("GITHUB_REPOSITORY") != REPO or os.environ.get("GITHUB_REF") != "refs/heads/main":
        raise RuntimeError("Wrong repository or branch")
    now = datetime.now(timezone.utc)
    payload = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    reason = eligibility(os.environ["GITHUB_EVENT_NAME"], payload, now)
    print(reason, flush=True)
    if not reason.startswith("ELIGIBLE"):
        return 0
    before = history()
    before_ids, _, _ = inspect_runs(before, now)
    allowed, reason = should_dispatch(before, now)
    print(reason, flush=True)
    if not allowed:
        return 0
    # Exactly one dispatch command. Even if it times out, reconcile via GET/list.
    try:
        p = command(["workflow", "run", WORKFLOW, "--repo", REPO, "--ref", BRANCH])
        print(f"Dispatch command exit={p.returncode}; verifying child", flush=True)
    except subprocess.TimeoutExpired:
        print("Ambiguous dispatch timeout; verifying child without retry", flush=True)
    for _ in range(8):
        time.sleep(5)
        try:
            _, daily, _ = inspect_runs(history(), now)
        except (ValueError, KeyError, RuntimeError, subprocess.TimeoutExpired):
            continue
        new_ids = daily - before_ids
        if len(new_ids) == 1:
            print("PASS child workflow_dispatch run:", next(iter(new_ids)), flush=True)
            return 0
        if len(new_ids) > 1:
            print("HOLD multiple new dispatch runs; no retry", flush=True)
            return 2
    print("HOLD no unique child verified; no repeated dispatch", flush=True)
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.TimeoutExpired) as error:
        print("HOLD:", type(error).__name__, flush=True)
        sys.exit(2)
