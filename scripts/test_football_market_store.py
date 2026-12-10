import tempfile
import unittest
from pathlib import Path
from football_market_store import store

class StoreTests(unittest.TestCase):
    def test_persistence_and_repeat(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"market.json"
            row={"snapshot_id":"a","prices":[2,3,4]}
            self.assertEqual(store(p,[row])["added"],1)
            original=p.read_bytes()
            self.assertEqual(store(p,[row])["duplicates"],1)
            self.assertEqual(p.read_bytes(),original)
    def test_conflict_preserves_archive(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"market.json"
            store(p,[{"snapshot_id":"a","prices":[2]}])
            original=p.read_bytes()
            with self.assertRaises(ValueError):
                store(p,[{"snapshot_id":"a","prices":[3]}])
            self.assertEqual(p.read_bytes(),original)
