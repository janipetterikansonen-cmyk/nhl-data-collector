import tempfile
import unittest
import hashlib
from pathlib import Path
from football_nhl_recovery_bundle import bundle

class NHLRecoveryBundleTests(unittest.TestCase):
    def test_exact_bytes_and_scope(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"data").mkdir()
            raw="NHL_raw_20261211_120000_123_1.json"
            report="NHL_report_20261211_120000_123_1.json"
            payload=b'{"synthetic":true}\n'
            for name in (raw,report,"NHL_raw_20261211_120000_124_1.json"):
                (root/"data"/name).write_bytes(payload)
            dest=root/"backup"
            result=bundle(root,dest,"123","1")
            self.assertEqual(set(result["files"]),{"data/"+raw,"data/"+report})
            for name,digest in result["files"].items():
                self.assertEqual((dest/name).read_bytes(),payload)
                self.assertEqual(digest,hashlib.sha256(payload).hexdigest())
            with self.assertRaises(FileExistsError):
                bundle(root,dest,"123","1")

    def test_invalid_identity_and_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"data").mkdir()
            with self.assertRaises(ValueError):
                bundle(root,root/"bad","../123","1")
            (root/"outside").write_text("outside")
            (root/"data/NHL_report_20261211_120000_123_1.json").symlink_to(root/"outside")
            with self.assertRaisesRegex(ValueError,"unsafe_source"):
                bundle(root,root/"backup","123","1")
