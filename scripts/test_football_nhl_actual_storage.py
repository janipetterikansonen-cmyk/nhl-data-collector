import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from football_nhl_actual_rehearsal import rehearse
from football_nhl_lock_adapter import rehearse_nhl
from test_football_nhl_actual_rehearsal import SOURCE
from test_football_full_chain import Backend

def git(directory,*args):
    return subprocess.check_output(["git",*args],cwd=directory,text=True,stderr=subprocess.STDOUT).strip()

class ActualStorageTests(unittest.TestCase):
    def test_collection_and_verified_git_storage(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            remote=root/"remote.git"
            work=root/"work"
            git(root,"init","--bare",str(remote))
            git(root,"clone",str(remote),str(work))
            git(work,"config","user.name","Offline test")
            git(work,"config","user.email","test@example.invalid")
            b=Backend()
            response=Mock(status_code=200)
            response.json.return_value=[{"fixtureId":"synthetic"}]
            def collect():
                self.assertEqual(b.state["owner"],"nhl")
                return rehearse(SOURCE,work,response)["success"]
            def persist():
                self.assertEqual(b.state["owner"],"nhl")
                git(work,"add","data")
                git(work,"commit","-m","Synthetic NHL collection")
                git(work,"push","origin","HEAD:refs/heads/archive-test")
                head=git(work,"rev-parse","HEAD")
                self.assertEqual(git(remote,"rev-parse","refs/heads/archive-test"),head)
                for p in (work/"data").glob("*.json"):
                    self.assertEqual(json.loads(git(remote,"show",head+":data/"+p.name)),json.loads(p.read_text()))
                return True
            with patch("builtins.print"):
                self.assertEqual(rehearse_nhl(b,"nhl",collect,persist),(True,"completed"))
            self.assertIsNone(b.state["owner"])
