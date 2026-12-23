import unittest
import os
import tempfile
from pathlib import Path
from unittest.mock import patch, Mock
import subprocess
import fastrhockey_scheduler as scheduler
from datetime import datetime, timezone
from fastrhockey_scheduler import eligibility, should_dispatch, FALLBACK

def dt(s):
    return datetime.fromisoformat(s.replace("Z","+00:00"))

NOW=dt("2026-12-24T11:00:00Z")

def run(event="schedule", conclusion="success", branch="main",
        created="2026-12-24T08:00:00Z"):
    return {"workflow_run":{"name":FALLBACK,"head_branch":branch,"event":event,
                            "conclusion":conclusion,"created_at":created}}

def child(event="workflow_dispatch", status="completed", created="2026-12-24T10:18:00Z", id=1):
    return {"databaseId":id,"createdAt":created,"event":event,"status":status,
            "conclusion":"failure" if status=="completed" else None}

class Tests(unittest.TestCase):
    def test_winter_slot(self):
        self.assertTrue(eligibility("schedule",{"schedule":"17 10 * * *"},NOW).startswith("ELIGIBLE"))
    def test_winter_wrong_slot(self):
        self.assertTrue(eligibility("schedule",{"schedule":"17 9 * * *"},NOW).startswith("SKIP"))
    def test_summer_slot(self):
        self.assertTrue(eligibility("schedule",{"schedule":"17 9 * * *"},dt("2026-07-24T09:18:00Z")).startswith("ELIGIBLE"))
    def test_summer_wrong_slot(self):
        self.assertTrue(eligibility("schedule",{"schedule":"17 10 * * *"},dt("2026-07-24T10:18:00Z")).startswith("SKIP"))
    def test_fallback_late(self):
        self.assertTrue(eligibility("workflow_run",run(),NOW).startswith("ELIGIBLE"))
    def test_fallback_early(self):
        self.assertTrue(eligibility("workflow_run",run(),dt("2026-12-24T10:16:00Z")).startswith("SKIP"))
    def test_fallback_manual_upstream(self):
        self.assertTrue(eligibility("workflow_run",run(event="workflow_dispatch"),NOW).startswith("SKIP"))
    def test_fallback_failed_upstream(self):
        self.assertTrue(eligibility("workflow_run",run(conclusion="failure"),NOW).startswith("SKIP"))
    def test_fallback_wrong_branch(self):
        self.assertTrue(eligibility("workflow_run",run(branch="audit/testing"),NOW).startswith("SKIP"))
    def test_fallback_prior_day(self):
        self.assertTrue(eligibility("workflow_run",run(created="2026-12-23T12:00:00Z"),NOW).startswith("SKIP"))
    def test_first_daily(self):
        self.assertTrue(should_dispatch([],NOW)[0])
    def test_failed_today_not_retried(self):
        self.assertFalse(should_dispatch([child()],NOW)[0])
    def test_yesterday_does_not_block(self):
        self.assertTrue(should_dispatch([child(created="2026-12-23T11:00:00Z")],NOW)[0])
    def test_active_push_blocks(self):
        self.assertFalse(should_dispatch([child(event="push",status="in_progress")],NOW)[0])
    def test_active_dispatch_blocks(self):
        self.assertFalse(should_dispatch([child(status="queued")],NOW)[0])
    def test_bad_history_holds(self):
        with self.assertRaises((ValueError,KeyError)):
            should_dispatch([{}],NOW)
    def test_wrong_event_rejected(self):
        self.assertTrue(eligibility("push",{},NOW).startswith("SKIP"))
    def test_manual_uses_same_dedup(self):
        self.assertTrue(eligibility("workflow_dispatch",{},NOW).startswith("ELIGIBLE"))
        self.assertFalse(should_dispatch([child()],NOW)[0])

    def test_api_read_failure_never_dispatches(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"event.json"; p.write_text("{}")
            env={"GITHUB_REPOSITORY":scheduler.REPO,"GITHUB_REF":"refs/heads/main",
                 "GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_EVENT_PATH":str(p)}
            with patch.dict(os.environ,env), patch.object(scheduler,"history",side_effect=RuntimeError("read failure")), patch.object(scheduler,"command") as command:
                with self.assertRaises(RuntimeError): scheduler.main()
                command.assert_not_called()

    def test_ambiguous_dispatch_reconciled_without_retry(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"event.json"; p.write_text("{}")
            env={"GITHUB_REPOSITORY":scheduler.REPO,"GITHUB_REF":"refs/heads/main",
                 "GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_EVENT_PATH":str(p)}
            discovered=child(created=datetime.now(timezone.utc).isoformat(),id=123)
            with patch.dict(os.environ,env), patch.object(scheduler,"history",side_effect=[[],[discovered]]), patch.object(scheduler,"command",side_effect=subprocess.TimeoutExpired("gh",30)) as command, patch.object(scheduler.time,"sleep"):
                self.assertEqual(scheduler.main(),0)
                command.assert_called_once()

    def test_unverified_dispatch_is_hold_without_retry(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"event.json"; p.write_text("{}")
            env={"GITHUB_REPOSITORY":scheduler.REPO,"GITHUB_REF":"refs/heads/main",
                 "GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_EVENT_PATH":str(p)}
            with patch.dict(os.environ,env), patch.object(scheduler,"history",return_value=[]), patch.object(scheduler,"command",return_value=Mock(returncode=1)) as command, patch.object(scheduler.time,"sleep"):
                self.assertEqual(scheduler.main(),2)
                command.assert_called_once()

if __name__=="__main__":
    unittest.main(verbosity=2)
