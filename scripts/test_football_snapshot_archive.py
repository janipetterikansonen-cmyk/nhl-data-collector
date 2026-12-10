import tempfile
import unittest
import hashlib
from pathlib import Path
from football_snapshot_archive import save_snapshot

class SnapshotTests(unittest.TestCase):
    def test_exact_bytes_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            raw=b'[ {"fixtureId": 1} ]'
            args=(d,"123-1",1,"2026-12-10T12:00:00+02:00",raw)
            meta=save_snapshot(*args)
            self.assertEqual(meta["sha256"],hashlib.sha256(raw).hexdigest())
            self.assertEqual(meta["price_type"],"observed_snapshot")
            self.assertEqual((Path(d)/"123-1/1/response.json").read_bytes(),raw)
            with self.assertRaises(FileExistsError):
                save_snapshot(*args)
    def test_invalid_inputs(self):
        with tempfile.TemporaryDirectory() as d:
            for run,stamp,raw in [("../x","2026-12-10T12:00:00+02:00",b"[]"),("123-1","2026-12-10T12:00:00",b"[]"),("123-1","2026-12-10T12:00:00+02:00",b"bad")]:
                with self.assertRaises(ValueError):
                    save_snapshot(d,run,1,stamp,raw)
