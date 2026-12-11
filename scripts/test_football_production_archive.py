import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from football_production_archive import persist_candidate
from test_football_nhl_actual_storage import git

class ProductionArchiveTests(unittest.TestCase):
    def test_disabled(self):
        with patch("football_production_archive.subprocess.run") as run:
            self.assertFalse(persist_candidate(".",[]))
            run.assert_not_called()

    def test_manifest_and_exact_remote_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            remote=root/"remote.git"
            work=root/"work"
            ref="refs/heads/football-oddspapi-pilot"
            git(root,"init","--bare",str(remote))
            git(root,"clone",str(remote),str(work))
            git(work,"config","user.name","Offline test")
            git(work,"config","user.email","test@example.invalid")
            git(work,"checkout","-b",ref.split("/")[-1])
            git(work,"commit","--allow-empty","-m","Initialize")
            git(work,"push","origin","HEAD:"+ref)
            path="data/football/archive/raw.json"
            target=work/path
            target.parent.mkdir(parents=True)
            target.write_bytes(b'{"synthetic":true}\n')
            for invalid in ("../escape","data/football/quota-ledger.json"):
                with self.assertRaises(ValueError):
                    persist_candidate(work,[invalid],True)
            self.assertTrue(persist_candidate(work,[path],True))
            self.assertTrue(persist_candidate(work,[path],True))
            self.assertEqual(git(remote,"show",ref+":"+path),'{"synthetic":true}')
            (work/"unexpected").write_text("unrelated")
            git(work,"add","unexpected")
            with self.assertRaises(ValueError):
                persist_candidate(work,[path],True)
