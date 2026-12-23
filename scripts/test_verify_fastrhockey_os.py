import tempfile
import unittest
from pathlib import Path
from verify_fastrhockey_os import NAMES, digest, verify

class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.obs=self.root/"observed"
        self.obs.mkdir()
        self.base=self.root/"baseline"
        for name in NAMES:
            (self.obs/name).write_bytes(name.encode())
        self.original="".join(f"{digest(name.encode())}  {name}\n" for name in sorted(NAMES))
        self.base.write_text(self.original)

    def test_exact(self):
        r=verify(self.base,self.obs)
        self.assertEqual(r["status"],"PASS")
        self.assertEqual(len(r["checks"]),8)
    def test_each_of_eight_detects_drift(self):
        for name in NAMES:
            with self.subTest(name=name):
                (self.obs/name).write_bytes(b"changed")
                r=verify(self.base,self.obs)
                self.assertEqual(r["status"],"HOLD")
                self.assertFalse(r["checks"][name]["match"])
                (self.obs/name).write_bytes(name.encode())
    def test_missing_observed(self):
        (self.obs/"architecture").unlink()
        self.assertEqual(verify(self.base,self.obs)["status"],"HOLD")
    def test_missing_manifest_entry(self):
        self.base.write_text("\n".join(self.original.splitlines()[1:])+"\n")
        self.assertEqual(verify(self.base,self.obs)["status"],"HOLD")
    def test_duplicate_entry(self):
        self.base.write_text(self.original+self.original.splitlines()[0]+"\n")
        self.assertEqual(verify(self.base,self.obs)["status"],"HOLD")
    def test_unexpected_path(self):
        self.base.write_text(self.original+"0"*64+"  ../escape\n")
        self.assertEqual(verify(self.base,self.obs)["status"],"HOLD")
    def test_malformed_digest(self):
        self.base.write_text("z"+self.original[1:])
        self.assertEqual(verify(self.base,self.obs)["status"],"HOLD")
    def test_symlink_observed(self):
        f=self.obs/"architecture"
        f.unlink(); f.symlink_to(self.obs/"r-version")
        self.assertEqual(verify(self.base,self.obs)["status"],"HOLD")
    def test_baseline_not_rewritten(self):
        (self.obs/"runner-image").write_bytes(b"changed")
        verify(self.base,self.obs)
        self.assertEqual(self.base.read_text(),self.original)

if __name__ == "__main__":
    unittest.main(verbosity=2)
