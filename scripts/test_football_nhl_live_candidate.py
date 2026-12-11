import tempfile
import unittest
import os
import requests
from football_nhl_live_candidate import run
from pathlib import Path
from unittest.mock import Mock,patch
from football_nhl_production_pipeline import run_nhl
from football_nhl_production_storage import persist_nhl
from football_nhl_actual_rehearsal import rehearse
from football_git_lock_backend import GitBackend,PRODUCTION_REF
from test_football_nhl_actual_rehearsal import SOURCE
from test_football_nhl_actual_storage import git

class NHLLiveCandidateTests(unittest.TestCase):
    def test_disabled(self):
        with patch.object(requests,"get") as get:
            self.assertEqual(run(".",None,None),(False,"production_disabled"))
            get.assert_not_called()

    def test_real_collection_storage_and_lock(self):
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
            previous=Path.cwd()
            def get(*args,**kwargs):
                self.assertEqual(backend.read()[1]["owner"],"1:1:job:nonce")
                return response
            try:
                os.chdir(work)
                with patch.dict(os.environ,{"GITHUB_RUN_ID":"1","GITHUB_RUN_ATTEMPT":"1","ODDSPAPI_API_KEY":"synthetic"}), patch.object(requests,"get",side_effect=get) as request, patch("builtins.print"):
                    self.assertEqual(run(work,("1","1","job","nonce"),root/"backup",True),(True,"completed"))
                    request.assert_called_once()
            finally:
                os.chdir(previous)
            self.assertEqual(backend.read()[1],{"owner":None,"generation":2})
            for p in (work/"data").glob("NHL_*.json"):
                self.assertEqual(git(remote,"show",ref+":"+str(p.relative_to(work))),p.read_text().strip())
