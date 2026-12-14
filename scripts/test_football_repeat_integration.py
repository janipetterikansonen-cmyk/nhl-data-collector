import unittest
from unittest.mock import patch, Mock
from datetime import datetime
import json
from football_repeat_candidate import ZONE, PILOT
import football_conservative_execute as e

class Integration(unittest.TestCase):
    def run_case(self, priority=(True,"ok"), second=None, owner=True, fail_reserve=False, expected=True):
        now=datetime(2026,12,18,12,2,tzinfo=ZONE)
        ledger={"cycle_start":"2026-11-27","status":"conservative_pilot_verified","baseline_reserved":24,"account_floor":98,"reservations":[{"run_id":PILOT,"reserved":2,"reserved_at":"2026-12-14T10:01:52+00:00"}]}
        account={"request_count":110,"request_limit":250,"valid_from":"2026-11-27T20:57:41.215706+00:00","valid_until":None}
        with patch.object(e,"datetime") as dt, patch.object(e.Path,"read_text",return_value=json.dumps(ledger)), patch.object(e,"priority_check",return_value=priority), patch.object(e,"observe",side_effect=[(account,now),(second or account,now)]), patch.object(e,"persist_reservation") as reserve, patch.object(e,"collect") as collect, patch.dict(e.os.environ,{"GITHUB_RUN_ID":"test","GITHUB_RUN_ATTEMPT":"1"}):
            dt.now.return_value=now
            if fail_reserve: reserve.side_effect=RuntimeError("storage failure")
            if fail_reserve or not owner:
                with self.assertRaises(RuntimeError): e.execute_conservative(True,approved=True,lock_verified=True,verify_owner=lambda:owner)
            else:
                self.assertEqual(e.execute_conservative(True,approved=True,lock_verified=True,verify_owner=lambda:owner)[0],expected)
            self.assertEqual(collect.call_count,int(expected and owner and not fail_reserve))
    def test_success(self): self.run_case()
    def test_nhl_busy(self): self.run_case(priority=(False,"nhl_busy"),expected=False)
    def test_nhl_unknown(self): self.run_case(priority=(False,"unknown"),expected=False)
    def test_account_changed(self): self.run_case(second={"request_count":111,"valid_from":"2026-11-27T20:57:41.215706+00:00","valid_until":None},expected=False)
    def test_owner_changed(self): self.run_case(owner=False,expected=False)
    def test_storage_failure(self): self.run_case(fail_reserve=True,expected=False)
