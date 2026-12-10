import tempfile
import json
import unittest
from pathlib import Path
from football_snapshot_archive import save_snapshot
from football_archive_pipeline import process
from test_football_market_rows import fixture

class PipelineTests(unittest.TestCase):
    def test_archive_to_research_and_replay(self):
        with tempfile.TemporaryDirectory() as d:
            raw=json.dumps([fixture()]).encode()
            save_snapshot(d,"123-1",1,"2026-12-10T12:00:00Z",raw)
            dest=Path(d)/"market.json"
            args=(d,dest,[("123-1/1",[17])])
            self.assertEqual(process(*args),{"added":2,"duplicates":0,"total":2,"rejected_fixtures":0})
            self.assertEqual(process(*args),{"added":0,"duplicates":2,"total":2,"rejected_fixtures":0})
    def test_corruption_blocks_update(self):
        with tempfile.TemporaryDirectory() as d:
            save_snapshot(d,"123-1",1,"2026-12-10T12:00:00Z",b"[]")
            (Path(d)/"123-1/1/response.json").write_bytes(b"[1]")
            dest=Path(d)/"market.json"
            with self.assertRaises(ValueError):
                process(d,dest,[("123-1/1",[17])])
            self.assertFalse(dest.exists())
