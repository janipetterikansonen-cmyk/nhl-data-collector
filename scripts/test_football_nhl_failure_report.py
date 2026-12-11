import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from football_nhl_production_pipeline import run_nhl
from football_nhl_production_storage import persist_nhl
from football_nhl_actual_rehearsal import rehearse
from football_git_lock_backend import GitBackend,PRODUCTION_REF
from test_football_nhl_actual_rehearsal import SOURCE
from test_football_nhl_actual_storage import git

class NHLFailureReportTests(unittest.TestCase):
    def test_real_collection_storage_and_lock(self):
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
            (work/"lock-state.json").write_text('{"owner":null,"generation":0}')
            git(work,"add","lock-state.json")
            git(work,"commit","-m","Initialize lock")
            git(work,"push","origin","HEAD:"+PRODUCTION_REF)
            git(work,"reset","--hard","HEAD~1")
            backend=GitBackend(work,PRODUCTION_REF)
            response=Mock(status_code=429)
            response.json.return_value=[{"fixtureId":"synthetic"}]
            def collect():
                self.assertEqual(backend.read()[1]["owner"],"1:1:job:nonce")
                return rehearse(SOURCE,work,response)["success"]
            def persist():
                self.assertEqual(backend.read()[1]["owner"],"1:1:job:nonce")
                files=[str(p.relative_to(work)) for p in (work/"data").glob("NHL_*.json")]
                return persist_nhl(work,files,"1","1",True)
            with patch("builtins.print"):
                self.assertEqual(run_nhl(work,("1","1","job","nonce"),collect,persist,True),(False,"work_failed_lock_retained"))
            self.assertEqual(backend.read()[1],{"owner":"1:1:job:nonce","generation":1})
            import json,subprocess
            reports=list((work/"data").glob("NHL_report_*.json"))
            self.assertEqual(len(reports),1)
            self.assertFalse(list((work/"data").glob("NHL_raw_*.json")))
            report=reports[0]
            self.assertFalse(json.loads(report.read_text())["success"])
            self.assertEqual(subprocess.check_output(["git","show",ref+":"+str(report.relative_to(work))],cwd=remote),report.read_bytes())
