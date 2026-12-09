import copy
import contextlib
import io
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch, Mock
import football_oddspapi_pilot as pilot

def fixture(tid, fid):
    now = datetime.now(timezone.utc)
    stamp = (now - timedelta(minutes=5)).isoformat()
    def market(ids):
        return {"marketActive": True, "outcomes": {oid: {"players": {"0": {"active": True, "price": 2.8 if len(ids)==3 else 1.9, "changedAt": stamp, "bookmakerChangedAt": stamp}}} for oid in ids}}
    return {"fixtureId": fid, "tournamentId": tid, "startTime": (now+timedelta(days=1)).isoformat(), "trueStartTime": None, "bookmakerOdds": {"pinnacle": {"bookmakerIsActive": True, "suspended": False, "markets": {"101": market(["101","102","103"]), "1010": market(["1010","1011"])}}}}

def response(data, status=200):
    return Mock(status_code=status, headers={}, json=Mock(return_value=data))

class OfflineTests(unittest.TestCase):
    def run_pilot(self, responses, fail=False):
        with tempfile.TemporaryDirectory() as tmp:
            old = os.getcwd()
            try:
                os.chdir(tmp)
                with patch.dict(os.environ, {"ODDSPAPI_API_KEY":"synthetic"}), patch.object(pilot.requests,"get",side_effect=responses) as get, patch.object(pilot.time,"sleep"), contextlib.redirect_stdout(io.StringIO()):
                    if fail:
                        with self.assertRaises(SystemExit): pilot.main()
                    else: pilot.main()
                    report = json.loads(Path("football-pilot-report.json").read_text())
                    return report, get.call_count
            finally: os.chdir(old)

    def test_classes(self):
        a = fixture(17,"a")
        b = fixture(18,"b")
        del b["bookmakerOdds"]["pinnacle"]["markets"]["1010"]
        c = fixture(8,"c")
        c["bookmakerOdds"]["pinnacle"]["markets"]["101"]["outcomes"]["101"]["players"]["0"]["price"] = 1
        d = fixture(23,"d")
        e = fixture(35,"e")
        e["bookmakerOdds"]["pinnacle"]["markets"]["1010"]["outcomes"]["1010"]["players"]["0"]["active"] = False
        f = fixture(34,"f")
        f["startTime"] = (datetime.now(timezone.utc)-timedelta(days=1)).isoformat()
        report,n = self.run_pilot([response([a,b,c]),response([d,e,f])])
        self.assertEqual(n,2)
        for req in report["requests"]:
            self.assertEqual(req["quality_audit"]["classes"], {"A":1,"B":1,"C":1})
        self.assertNotIn('"price": 2.8',json.dumps(report))

    def test_rate_limit_stops(self):
        report,n = self.run_pilot([response([],429)],fail=True)
        self.assertEqual(n,1)
        self.assertEqual(report["requests"][0]["http_status"],429)

if __name__ == "__main__":
    unittest.main()
