import tempfile
import unittest
from pathlib import Path
from football_recovery_bundle import bundle
from football_recovery_restore import restore

class RecoveryRestoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.source=self.root/"source"
        self.backup=self.root/"backup"
        self.target=self.root/"target"
        self.name="data/football/archive/123-1/1/response.json"
        p=self.source/self.name
        p.parent.mkdir(parents=True)
        p.write_bytes(b'{"synthetic":true}\n')
        bundle(self.source,self.backup,"123-1")

    def test_restore_and_idempotence(self):
        self.assertEqual(restore(self.backup,self.target),[self.name])
        self.assertEqual((self.target/self.name).read_bytes(),(self.source/self.name).read_bytes())
        self.assertEqual(restore(self.backup,self.target),[self.name])

    def test_corruption(self):
        (self.backup/self.name).write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError,"hash_mismatch"):
            restore(self.backup,self.target)
        self.assertFalse((self.target/self.name).exists())

    def test_overwrite(self):
        p=self.target/self.name
        p.parent.mkdir(parents=True)
        p.write_bytes(b"original")
        with self.assertRaisesRegex(ValueError,"overwrite_forbidden"):
            restore(self.backup,self.target)
        self.assertEqual(p.read_bytes(),b"original")

    def test_missing(self):
        (self.backup/self.name).unlink()
        with self.assertRaises(FileNotFoundError):
            restore(self.backup,self.target)
        self.assertFalse((self.target/self.name).exists())
