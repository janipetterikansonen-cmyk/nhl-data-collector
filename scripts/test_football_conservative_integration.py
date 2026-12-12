import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from datetime import datetime
import football_conservative_execute as guard
from football_conservative_policy import VALID_FROM
import football_oddspapi_pilot as collector
import football_production_pipeline as pipeline
from football_git_lock_backend import PRODUCTION_REF
import os
from football_archive_pipeline import process
REF="refs/heads/football-oddspapi-pilot"
from football_quota_guard import ZONE, cycle
from test_football_full_chain import Backend
from test_football_market_rows import fixture
from test_football_nhl_actual_storage import git

class ConservativeIntegrationTests(unittest.TestCase):
    def test_guard_collector_archive_git(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            remote=root/"remote.git"
            work=root/"work"
            git(root,"init","--bare",str(remote))
            git(root,"clone",str(remote),str(work))
            git(work,"config","user.name","Offline test")
            git(work,"config","user.email","test@example.invalid")
            git(work,"checkout","-b",REF.split("/")[-1])
            git(work,"commit","--allow-empty","-m","Initialize")
            git(work,"push","origin","HEAD:"+REF)
            (work/"lock-state.json").write_text('{"owner":null,"generation":0}')
            git(work,"add","lock-state.json")
            git(work,"commit","-m","Initialize lock")
            git(work,"push","origin","HEAD:"+PRODUCTION_REF)
            git(work,"reset","--hard","HEAD~1")
            from football_git_lock_backend import GitBackend
            b=GitBackend(work,PRODUCTION_REF)
            archive=work/"data/football/archive"
            now=datetime(2026,12,12,12,tzinfo=ZONE)
            start=cycle(now.date())[0]
            ledger=work/"data/football/quota-ledger.json"
            ledger.parent.mkdir(parents=True)
            ledger.write_text(json.dumps({"cycle_start":start.isoformat(),"baseline_reserved":24,"reservations":[],"status":"conservative_pilot_verified","reset_confirmed":False}))
            git(work,"add","data/football/quota-ledger.json")
            git(work,"commit","-m","Synthetic verified ledger")
            git(work,"push","origin","HEAD:"+REF)
            config=json.loads(Path(collector.__file__).with_name("football_pilot_leagues.json").read_text())
            ids={x["name"]:x["candidate_tournament_id"] for x in config["leagues"] if x["verified"] is True}
            groups=[[ids[n] for n in names] for names in (("Premier League","Championship","La Liga"),("Serie A","Bundesliga","Ligue 1"))]
            responses=[]
            for i,group in enumerate(groups):
                f=fixture()
                f.update(fixtureId=str(i),tournamentId=group[0])
                raw=json.dumps([f]).encode()
                response=Mock(status_code=200,content=raw)
                response.json.return_value=json.loads(raw)
                responses.append(response)
            events=[]
            original_write_text=Path.write_text
            from football_ledger_store import persist_reservation
            def reserve(*args):
                self.assertEqual(b.read()[1]["owner"],"1:1:job:nonce")
                with patch.object(collector.Path,"write_text",original_write_text):
                    persist_reservation(*args)
                events.append("reserve")
            with patch.dict("os.environ",{"GITHUB_RUN_ID":"1","GITHUB_RUN_ATTEMPT":"1","ODDSPAPI_API_KEY":"fake"}), patch.object(guard,"priority_check",return_value=(True,"ok")), patch.object(guard,"persist_reservation",side_effect=reserve), patch.object(guard,"parse_account",return_value={"request_limit":250,"request_count":91,"valid_from":VALID_FROM,"valid_until":None}), patch.object(guard,"datetime") as clock, patch.object(collector.requests,"get",side_effect=[Mock(status_code=200),Mock(status_code=200)]+responses) as get, patch.object(collector,"utc",return_value="2026-12-10T12:00:00Z"), patch.object(collector.time,"sleep"), patch.object(collector.Path,"write_text",autospec=True), patch("builtins.print"):
                clock.now.return_value=now
                old=Path.cwd()
                try:
                    os.chdir(work)
                    self.assertEqual(pipeline.run_football(work,("1","1","job","nonce"),True,conservative_approved=True),(True,"collected"))
                finally:
                    os.chdir(old)
                head=git(remote,"rev-parse",REF)
                self.assertEqual(len(json.loads(git(remote,"show",head+":data/football/archive/market.json"))),4)
                for p in archive.rglob("*.json"):
                    self.assertEqual(json.loads(git(remote,"show",head+":"+str(p.relative_to(work)))),json.loads(p.read_text()))
                self.assertEqual(get.call_count,4)
                saved=json.loads(git(remote,"show",head+":data/football/quota-ledger.json"))
                self.assertEqual(saved["reservations"][0]["run_id"],"1-1")
                self.assertEqual(saved["reservations"][0]["reserved"],2)
            self.assertEqual(events,["reserve"])
            self.assertEqual(b.read()[1],{"owner":None,"generation":2})
