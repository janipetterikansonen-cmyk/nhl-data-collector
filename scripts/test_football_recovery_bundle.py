import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from football_recovery_bundle import bundle

class RecoveryBundleTests(unittest.TestCase):
    def test_partial_exact_bytes_and_scope(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"work"
            p=root/"data/football/archive/123-1/1/response.json"
            p.parent.mkdir(parents=True)
            p.write_bytes(b'{"synthetic":true}\n')
            (p.parent/"metadata.json").write_text('{"synthetic":true}')
            (root/"secret.txt").write_text("synthetic-secret")
            dest=Path(d)/"backup"
            manifest=bundle(root,dest,"123-1")
            self.assertEqual(len(manifest),2)
            for name,digest in manifest.items():
                self.assertEqual((dest/name).read_bytes(),(root/name).read_bytes())
                self.assertEqual(hashlib.sha256((dest/name).read_bytes()).hexdigest(),digest)
            self.assertFalse((dest/"secret.txt").exists())
            self.assertEqual(json.loads((dest/"manifest.json").read_text())["status"],"incomplete_unverified")
            with self.assertRaises(FileExistsError):
                bundle(root,dest,"123-1")

    def test_missing_and_invalid(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with self.assertRaises(ValueError):
                bundle(root,root/"bad","../escape")
            self.assertEqual(bundle(root,root/"empty","123-1"),{})
            self.assertEqual(json.loads((root/"empty/manifest.json").read_text())["files"],{})
