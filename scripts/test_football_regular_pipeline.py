import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from football_regular_admission import POLICY_PATH, initial_ledger
from test_football_regular_cycle import at, policy, event, ctx, account
import football_production_pipeline as pipeline
import football_regular_ledger_store as store
import football_conservative_execute as conservative
import football_guarded_pilot as guarded
import football_oddspapi_pilot as pilot

class RegularPipeline(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name).resolve()
        self.cwd=Path.cwd()
        os.chdir(self.root)
        self.p=policy()
        self.path=Path(POLICY_PATH);self.path.parent.mkdir(parents=True)
        self.path.write_text(json.dumps(self.p))
        Path("event.json").write_text(json.dumps(event()))
        c=ctx()
        self.env={"GITHUB_EVENT_PATH":str(self.root/"event.json"),"GITHUB_EVENT_NAME":c["event_name"],
                  "GITHUB_REF":c["ref"],"GITHUB_RUN_ATTEMPT":c["run_attempt"],"GITHUB_REPOSITORY":c["repository"]}
        self.identity=("100","1","collect","nonce")
        self.ledger=initial_ledger(self.p)
        self.events=[]
    def tearDown(self):
        os.chdir(self.cwd);self.tmp.cleanup()
    def run_it(self, **kw):
        with patch.dict(os.environ,self.env,clear=True),patch.object(pipeline,"datetime") as clock:
            clock.now.return_value=at()
            return pipeline.run_football(self.root,self.identity,approved=True,regular_mode=True,**kw)
    def test_disabled_no_lock(self):
        self.p["approved"]=False;self.path.write_text(json.dumps(self.p))
        with patch.object(pipeline,"run_candidate") as run:
            self.assertFalse(self.run_it()[0]);run.assert_not_called()
    def test_conflicting_modes(self):
        with patch.object(pipeline,"run_candidate") as run:
            self.assertFalse(self.run_it(event_mode=True)[0]);run.assert_not_called()
    def test_success_routes_existing_lock_and_archive(self):
        def reserve(old,new,p):
            self.assertEqual(old,self.ledger);self.assertEqual(p,self.p)
            self.ledger=copy.deepcopy(new);self.events.append("reserved");return True
        def collect(archive_root,before_request):
            self.assertTrue(before_request());self.events.append("odds")
            self.assertTrue(before_request());self.events.append("odds")
        def run(kind,directory,identity,execute,finalize,archive,approved):
            self.assertEqual((kind,directory,identity,approved),("football",self.root,self.identity,True))
            self.events.append("lock-acquired")
            result=execute(activate=True,archive_root=archive)
            self.assertTrue(result[0])
            self.assertTrue(finalize());self.events.append("archive-verified")
            return result
        with patch.object(pipeline,"run_candidate",side_effect=run),patch.object(pipeline,"GitBackend") as backend, \
             patch.object(store,"read_verified_ledger",side_effect=lambda:copy.deepcopy(self.ledger)), \
             patch.object(store,"persist_regular",side_effect=reserve),patch.object(conservative,"observe",return_value=(account(self.p),at())), \
             patch.object(guarded,"priority_check",return_value=(True,"clear")),patch.object(pilot,"main",side_effect=collect), \
             patch.object(pipeline,"process"),patch.object(pipeline,"persist_candidate",return_value=True) as persist:
            backend.return_value.read.return_value=("mock",{"owner":pipeline.owner_id(*self.identity)})
            self.assertEqual(self.run_it(),(True,"collected"))
            persist.assert_called_once_with(self.root,["data/football/archive/market.json",
                "data/football/archive/100-1/1/response.json","data/football/archive/100-1/1/metadata.json",
                "data/football/archive/100-1/2/response.json","data/football/archive/100-1/2/metadata.json"],approved=True)
        self.assertEqual(self.events,["lock-acquired","reserved","odds","odds","archive-verified"])
