import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from football_nhl_production_storage import persist_nhl
from test_football_nhl_actual_storage import git

class NHLMainStorageTests(unittest.TestCase):
    def test_disabled(self):
        with patch("football_nhl_production_storage.subprocess.run") as run:
            self.assertFalse(persist_nhl(".",[],"1","1"))
            run.assert_not_called()

    def test_storage_and_overwrite_rejection(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            remote=root/"remote.git"
            work=root/"work"
            ref="refs/heads/main"
            git(root,"init","--bare",str(remote))
            git(root,"clone",str(remote),str(work))
            git(work,"config","user.name","Offline test")
            git(work,"config","user.email","test@example.invalid")
            git(work,"checkout","-b",ref.split("/")[-1])
            git(work,"commit","--allow-empty","-m","Initialize")
            git(work,"push","origin","HEAD:"+ref)
            (work/"data").mkdir()
            raw="data/NHL_raw_20261211_120000_123_1.json"
            report="data/NHL_report_20261211_120000_123_1.json"
            for p in (raw,report):
                (work/p).write_bytes(b'{"synthetic":true}\n')
            for files in ([raw],[report,report],[report,"data/other.json"]):
                with self.assertRaises(ValueError):
                    persist_nhl(work,files,"123","1",True,target_branch="main")
            with self.assertRaisesRegex(ValueError,"wrong_branch"):
                persist_nhl(work,[raw,report],"123","1",True)
            self.assertTrue(persist_nhl(work,[raw,report],"123","1",True,target_branch="main"))
            self.assertTrue(persist_nhl(work,[raw,report],"123","1",True,target_branch="main"))
            head=git(remote,"rev-parse",ref)
            (work/raw).write_text("changed")
            with self.assertRaises(ValueError):
                persist_nhl(work,[raw,report],"123","1",True,target_branch="main")
            self.assertEqual(git(remote,"rev-parse",ref),head)
            self.assertEqual(git(remote,"show",ref+":"+raw),'{"synthetic":true}')
