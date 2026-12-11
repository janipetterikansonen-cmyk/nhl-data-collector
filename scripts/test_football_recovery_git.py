import tempfile
import unittest
import subprocess
from pathlib import Path
from football_recovery_bundle import bundle
from football_recovery_restore import restore
from football_production_archive import persist_candidate

def git(cwd,*args):
    return subprocess.check_output(["git",*args],cwd=cwd).strip()

class RecoveryGitTests(unittest.TestCase):
    def test_restore_to_remote(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            remote=root/"remote.git"
            git(root,"init","--bare",str(remote))
            work=root/"work"
            git(root,"clone",str(remote),str(work))
            git(work,"config","user.email","test@example.invalid")
            git(work,"config","user.name","Offline test")
            git(work,"checkout","-b","football-oddspapi-pilot")
            git(work,"commit","--allow-empty","-m","init")
            git(work,"push","-u","origin","football-oddspapi-pilot")
            source=root/"lost-run"
            name="data/football/archive/123-1/1/response.json"
            p=source/name
            p.parent.mkdir(parents=True)
            raw=b'{"synthetic":true}\n'
            p.write_bytes(raw)
            backup=root/"backup"
            bundle(source,backup,"123-1")
            p.unlink()
            files=restore(backup,work)
            self.assertTrue(persist_candidate(work,files,approved=True))
            self.assertEqual(subprocess.check_output(["git","show","refs/heads/football-oddspapi-pilot:"+name],cwd=remote),raw)
            self.assertTrue(persist_candidate(work,files,approved=True))
            (work/name).write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError,"raw_overwrite_forbidden"):
                persist_candidate(work,files,approved=True)
            self.assertEqual(subprocess.check_output(["git","show","refs/heads/football-oddspapi-pilot:"+name],cwd=remote),raw)
            self.assertEqual(git(work,"diff","--cached","--name-only"),b"")
