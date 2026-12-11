import tempfile
import unittest
from pathlib import Path
from football_git_lock_backend import GitBackend, REF, PRODUCTION_REF
from football_lock_cas import change
from test_football_nhl_actual_storage import git

class RefIsolationTests(unittest.TestCase):
    def test_isolated_refs_in_local_remote(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            remote=root/"remote.git"
            work=root/"work"
            git(root,"init","--bare",str(remote))
            git(root,"clone",str(remote),str(work))
            git(work,"config","user.name","Offline test")
            git(work,"config","user.email","test@example.invalid")
            (work/"lock-state.json").write_text('{"owner":null,"generation":0}')
            git(work,"add","lock-state.json")
            git(work,"commit","-m","Initialize")
            for ref in (REF,PRODUCTION_REF):
                git(work,"push","origin","HEAD:"+ref)
            test=GitBackend(work)
            prod=GitBackend(work,PRODUCTION_REF)
            self.assertTrue(change(test,"test-owner","acquire"))
            self.assertEqual(prod.read()[1],{"owner":None,"generation":0})
            self.assertTrue(change(prod,"prod-owner","acquire"))
            self.assertEqual(test.read()[1],{"owner":"test-owner","generation":1})
            self.assertTrue(change(prod,"prod-owner","release"))
            self.assertEqual(prod.read()[1],{"owner":None,"generation":2})
            self.assertEqual(test.read()[1],{"owner":"test-owner","generation":1})
            with self.assertRaises(ValueError):
                GitBackend(work,"refs/heads/main")
