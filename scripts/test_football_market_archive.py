import hashlib
import json
import unittest
from football_market_archive import transform
from test_football_market_rows import fixture

class ArchiveTests(unittest.TestCase):
    def test_duplicate_fixture(self):
        raw=json.dumps([fixture(),fixture()]).encode()
        meta={"sha256":hashlib.sha256(raw).hexdigest(),"received_at":"2026-12-10T12:00:00Z"}
        result=transform(raw,meta,[17])
        self.assertEqual(len(result["rows"]),2)
        self.assertEqual(result["rejected_fixtures"],1)
    def test_checksum_failure(self):
        with self.assertRaises(ValueError):
            transform(b"[]",{"sha256":"wrong"},[17])
