import tempfile
import unittest
import hashlib,json,os,shutil
from pathlib import Path
from unittest.mock import Mock,patch
from football_nhl_production_pipeline import run_nhl
from football_nhl_production_storage import persist_nhl
from football_nhl_actual_rehearsal import rehearse
from football_git_lock_backend import GitBackend,PRODUCTION_REF
from test_football_nhl_actual_rehearsal import SOURCE
from test_football_nhl_actual_storage import git

class NHLMainRecoveryTests(unittest.TestCase):
    def test_disabled(self):
        with patch("football_nhl_production_pipeline.run_candidate") as run:
            self.assertEqual(run_nhl(".",None,None,None),(False,"production_disabled"))
            run.assert_not_called()

    def test_failed_storage_preserves_backup_and_lock(self):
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
            (work/"lock-state.json").write_text('{"owner":null,"generation":0}')
            git(work,"add","lock-state.json")
            git(work,"commit","-m","Initialize lock")
            git(work,"push","origin","HEAD:"+PRODUCTION_REF)
            git(work,"reset","--hard","HEAD~1")
            backend=GitBackend(work,PRODUCTION_REF)
            response=Mock(status_code=200)
            response.json.return_value=[{"fixtureId":"synthetic"}]
            def collect():
                self.assertEqual(backend.read()[1]["owner"],"1:1:job:nonce")
                return rehearse(SOURCE,work,response)["success"]
            def persist():
                self.assertEqual(backend.read()[1]["owner"],"1:1:job:nonce")
                files=[str(p.relative_to(work)) for p in (work/"data").glob("NHL_*.json")]
                raise RuntimeError("simulated_push_failure")
            backup=root/"backup"
            with patch("builtins.print"):
                self.assertEqual(run_nhl(work,("1","1","job","nonce"),collect,persist,True,recovery_destination=backup),(False,"work_failed_lock_retained"))
            self.assertEqual(backend.read()[1],{"owner":"1:1:job:nonce","generation":1})
            manifest=json.loads((backup/"manifest.json").read_text())
            self.assertEqual(len(manifest["files"]),2)
            for name,digest in manifest["files"].items():
                self.assertEqual((backup/name).read_bytes(),(work/name).read_bytes())
                self.assertEqual(hashlib.sha256((backup/name).read_bytes()).hexdigest(),digest)
            export=os.environ.get("NHL_RECOVERY_TEST_EXPORT")
            if export:
                shutil.copytree(backup,export)
