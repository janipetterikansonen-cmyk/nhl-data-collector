import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from datetime import datetime
import football_guarded_pilot as guard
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

class JointProductionTests(unittest.TestCase):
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
            from football_nhl_production_pipeline import run_nhl
            from football_nhl_production_storage import persist_nhl
            from football_nhl_actual_rehearsal import rehearse
            from test_football_nhl_actual_rehearsal import SOURCE
            other=root/"other"
            git(root,"clone","-b",REF.split("/")[-1],str(remote),str(other))
            git(other,"config","user.name","Offline test")
            git(other,"config","user.email","test@example.invalid")
            response=Mock(status_code=200)
            response.json.return_value=[{"fixtureId":"synthetic-nhl"}]
            def collect_nhl():
                with patch.object(pipeline,"execute") as execute:
                    old=Path.cwd()
                    try:
                        os.chdir(other)
                        self.assertEqual(pipeline.run_football(other,("2","1","job","nonce"),True),(False,"lock_unavailable"))
                        execute.assert_not_called()
                    finally:
                        os.chdir(old)
                return rehearse(SOURCE,work,response)["success"]
            def persist():
                files=[str(p.relative_to(work)) for p in (work/"data").glob("NHL_*.json")]
                return persist_nhl(work,files,"1","1",True)
            with patch("builtins.print"):
                self.assertEqual(run_nhl(work,("1","1","nhl","nonce"),collect_nhl,persist,True),(True,"completed"))
            self.assertEqual(b.read()[1],{"owner":None,"generation":2})
            archive=work/"data/football/archive"
            now=datetime(2026,12,10,14,tzinfo=ZONE)
            start=cycle(now.date())[0]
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
            def reserve(*args):
                self.assertEqual(b.read()[1]["owner"],"1:1:job:nonce")
                events.append("reserve")
            with patch.dict("os.environ",{"GITHUB_RUN_ID":"1","GITHUB_RUN_ATTEMPT":"1","ODDSPAPI_API_KEY":"fake"}), patch.object(guard,"priority_check",return_value=(True,"ok")), patch.object(guard,"preflight",side_effect=lambda observation: (observation.update({"request_count":100}) or (True,"ok",start,11))), patch.object(guard,"persist_reservation",side_effect=reserve), patch.object(guard,"parse_account",return_value={"request_limit":250,"request_count":100}), patch.object(guard,"datetime") as clock, patch.object(collector.requests,"get",side_effect=[Mock(status_code=200)]+responses) as get, patch.object(collector,"utc",return_value="2026-12-10T12:00:00Z"), patch.object(collector.time,"sleep"), patch.object(collector.Path,"write_text",autospec=True), patch("builtins.print"):
                clock.now.return_value=now
                old=Path.cwd()
                try:
                    os.chdir(work)
                    self.assertEqual(pipeline.run_football(work,("1","1","job","nonce"),True),(True,"collected"))
                finally:
                    os.chdir(old)
                head=git(remote,"rev-parse",REF)
                self.assertEqual(len(json.loads(git(remote,"show",head+":data/football/archive/market.json"))),4)
                for p in archive.rglob("*.json"):
                    self.assertEqual(json.loads(git(remote,"show",head+":"+str(p.relative_to(work)))),json.loads(p.read_text()))
                self.assertEqual(get.call_count,3)
            self.assertEqual(events,["reserve"])
            self.assertEqual(b.read()[1],{"owner":None,"generation":4})
