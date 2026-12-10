import subprocess
import tempfile
import unittest
from pathlib import Path
from football_archive_git import persist

class GitArchiveTests(unittest.TestCase):
    def test_persist_and_verify_remote(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            def git(cwd,*args):
                return subprocess.run(["git",*args],cwd=cwd,check=True,capture_output=True,text=True).stdout.strip()
            git(root,"init","--bare","remote.git")
            git(root,"clone",str(root/"remote.git"),"work")
            w=root/"work"
            git(w,"config","user.name","Test")
            git(w,"config","user.email","test@example.invalid")
            git(w,"checkout","-b","football-archive-storage-test")
            git(w,"commit","--allow-empty","-m","initial")
            git(w,"push","origin","HEAD")
            p=w/"data/football/archive-test/market.json"
            p.parent.mkdir(parents=True)
            p.write_text("[]")
            sha=persist(w)
            self.assertEqual(git(root/"remote.git","show",sha+":data/football/archive-test/market.json"),"[]")
            self.assertEqual(persist(w),sha)
    def test_wrong_branch_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["git","init","-b","main",d],check=True,capture_output=True)
            with self.assertRaises(ValueError):
                persist(d)
