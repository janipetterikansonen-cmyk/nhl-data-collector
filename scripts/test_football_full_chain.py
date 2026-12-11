"""Offline integration of lock, quota guard and archive persistence."""
import json
import tempfile
import unittest
from pathlib import Path
from datetime import datetime
from unittest.mock import patch, Mock
import football_guarded_pilot as pilot
from football_quota_guard import ZONE, cycle
from football_lock_runner import run_locked
from football_snapshot_archive import save_snapshot
from football_archive_pipeline import process
from test_football_market_rows import fixture

class Backend:
    def __init__(self):
        self.state={"owner":None,"generation":0}
    def read(self):
        return self.state["generation"],dict(self.state)
    def compare_and_set(self,version,state):
        if version!=self.state["generation"]:
            return False
        self.state=state
        return True

class FullChainTests(unittest.TestCase):
    def test_guard_lock_archive(self):
        now=datetime(2026,12,20,12,tzinfo=ZONE)
        start=cycle(now.date())[0]
        for failure in (False,True):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as d:
                backend=Backend()
                events=[]
                dest=Path(d)/"market.json"
                def reserve(*args):
                    self.assertEqual(backend.state["owner"],"football")
                    events.append("reserve")
                    if failure:
                        raise RuntimeError("reservation_failed")
                def collect():
                    self.assertEqual(events,["reserve"])
                    self.assertEqual(backend.state["owner"],"football")
                    save_snapshot(d,"1-1",1,"2026-12-10T12:00:00Z",json.dumps([fixture()]).encode())
                    self.assertEqual(process(d,dest,[("1-1/1",[17])])["added"],2)
                    events.append("archive")
                def work():
                    self.assertEqual(pilot.execute(True),(True,"collected"))
                with patch.dict("os.environ",{"GITHUB_RUN_ID":"1","GITHUB_RUN_ATTEMPT":"1","ODDSPAPI_API_KEY":"fake"}), patch.object(pilot,"priority_check",return_value=(True,"ok")), patch.object(pilot,"preflight",side_effect=lambda observation: (observation.update({"request_count":100}) or (True,"ok",start,11))), patch.object(pilot,"persist_reservation",side_effect=reserve), patch.object(pilot.requests,"get",return_value=Mock(status_code=200)) as get, patch.object(pilot,"parse_account",return_value={"request_limit":250,"request_count":100}), patch.object(pilot,"datetime") as clock, patch.object(pilot,"collect",side_effect=collect):
                    clock.now.return_value=now
                    result=run_locked(backend,"football",work)
                    self.assertEqual(result[0],not failure)
                    self.assertEqual(dest.exists(),not failure)
                    if failure:
                        get.assert_not_called()
                        self.assertEqual(backend.state["owner"],"football")
                    else:
                        self.assertEqual(events,["reserve","archive"])
                        self.assertIsNone(backend.state["owner"])
