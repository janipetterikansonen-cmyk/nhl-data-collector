"""Verify the actual collector stops before its second request, with fakes only."""
import importlib.util
import json
import os
import shutil
import sys
import types
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

SOURCE = Path(__file__).with_name("football_oddspapi_pilot.py").resolve()

class NoNetworkCollectorTest(unittest.TestCase):
    def test_second_request_rejected_without_real_network(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            script=root/SOURCE.name
            shutil.copyfile(SOURCE,script)
            leagues=[{"name":n,"candidate_tournament_id":i,"verified":True} for i,n in enumerate(
                ["Premier League","Championship","La Liga","Serie A","Bundesliga","Ligue 1"],1)]
            (root/"football_pilot_leagues.json").write_text(json.dumps({"leagues":leagues}))
            response=Mock(status_code=200)
            response.json.return_value=[{"tournamentId":1,"fixtureId":"synthetic","startTime":"2026-12-25T10:00:00Z","bookmakerOdds":{}}]
            requests=types.ModuleType("requests"); requests.get=Mock(return_value=response)
            archive=types.ModuleType("football_snapshot_archive"); archive.save_snapshot=Mock(side_effect=AssertionError("archive forbidden"))
            with patch.dict(sys.modules,{"requests":requests,"football_snapshot_archive":archive}), \
                 patch.dict(os.environ,{"ODDSPAPI_API_KEY":"FAKE_TEST_KEY"}):
                spec=importlib.util.spec_from_file_location("collector_under_test",script)
                module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
                gate=Mock(side_effect=[True,False])
                old=Path.cwd()
                try:
                    os.chdir(root)
                    with patch.object(module.time,"sleep"), patch("builtins.print"):
                        with self.assertRaises(SystemExit) as raised:
                            module.main(before_request=gate)
                    self.assertEqual(raised.exception.code,1)
                    report=json.loads((root/"football-pilot-report.json").read_text())
                    self.assertEqual(len(report["requests"]),2)
                    self.assertEqual(report["requests"][1]["error"],"RuntimeError")
                    self.assertEqual(requests.get.call_count,1)
                    self.assertEqual(gate.call_count,2)
                    archive.save_snapshot.assert_not_called()
                finally:
                    os.chdir(old)

if __name__=="__main__":
    unittest.main(verbosity=2)
