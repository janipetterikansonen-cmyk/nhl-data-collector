import unittest
import tempfile
import json
from pathlib import Path
from unittest.mock import patch, Mock
import football_oddspapi_pilot as pilot

class SnapshotIntegrationTests(unittest.TestCase):
    def test_two_responses_archived_without_network(self):
        with tempfile.TemporaryDirectory() as d, patch.dict("os.environ",{"ODDSPAPI_API_KEY":"fake","GITHUB_RUN_ID":"123","GITHUB_RUN_ATTEMPT":"1"}), patch.object(pilot.requests,"get") as get, patch.object(pilot.time,"sleep"), patch.object(pilot,"print",create=True), patch.object(pilot.Path,"write_text",autospec=True):
            raw=b'[{"fixtureId":1,"tournamentId":17,"bookmakerOdds":{}}]'
            get.return_value=Mock(status_code=200,content=raw)
            get.return_value.json.return_value=json.loads(raw)
            pilot.main(archive_root=d)
            self.assertEqual(get.call_count,2)
            for group in (1,2):
                folder=Path(d)/"123-1"/str(group)
                self.assertEqual((folder/"response.json").read_bytes(),raw)
                self.assertEqual(json.loads((folder/"metadata.json").read_text())["group"],group)

    def test_http_failure_stops_second_request(self):
        with tempfile.TemporaryDirectory() as d, patch.dict("os.environ",{"ODDSPAPI_API_KEY":"fake","GITHUB_RUN_ID":"123","GITHUB_RUN_ATTEMPT":"1"}), patch.object(pilot.requests,"get",return_value=Mock(status_code=429,headers={})) as get, patch.object(pilot,"print",create=True), patch.object(pilot.Path,"write_text",autospec=True):
            with self.assertRaises(SystemExit):
                pilot.main(archive_root=d)
            self.assertEqual(get.call_count,1)
            self.assertEqual(list(Path(d).iterdir()),[])
