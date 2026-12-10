import tempfile
import subprocess
import unittest
from pathlib import Path
from football_git_lock_backend import GitBackend, REF
from football_lock_cas import change

class GitBackendTests(unittest.TestCase):
    def test_real_local_git_conflict_and_release(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            remote=root/"remote.git"
            def git(cwd,*args):
                return subprocess.run(["git",*args],cwd=cwd,check=True,capture_output=True,text=True).stdout.strip()
            git(root,"init","--bare",str(remote))
            a=root/"a"
            b=root/"b"
            git(root,"clone",str(remote),str(a))
            git(root,"clone",str(remote),str(b))
            for p in (a,b):
                git(p,"config","user.email","test@example.invalid")
                git(p,"config","user.name","Offline Test")
            (a/"lock-state.json").write_text('{"owner":null,"generation":0}')
            git(a,"add","lock-state.json")
            git(a,"commit","-m","Initial")
            git(a,"push","origin","HEAD:"+REF)
            x,y=GitBackend(a),GitBackend(b)
            stale,_=y.read()
            self.assertTrue(change(x,"a","acquire"))
            with self.assertRaises(subprocess.CalledProcessError):
                y.compare_and_set(stale,{"owner":"b","generation":1})
            self.assertFalse(change(y,"b","release"))
            self.assertTrue(change(x,"a","release"))
            self.assertTrue(change(y,"b","acquire"))
            self.assertEqual(x.read()[1],{"owner":"b","generation":3})
