import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from datetime import datetime
import football_guarded_pilot as guard
import football_oddspapi_pilot as collector
from football_locked_collection import collect_locked
from football_archive_pipeline import process
from football_archive_git import persist, REF
from football_quota_guard import ZONE, cycle
from football_git_lock_backend import GitBackend, REF as LOCK_REF
from football_nhl_actual_rehearsal import rehearse
from football_nhl_lock_adapter import rehearse_nhl
from test_football_nhl_actual_rehearsal import SOURCE
from test_football_market_rows import fixture
from test_football_nhl_actual_storage import git

class SuccessfulJointTests(unittest.TestCase):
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
            archive=work/"data/football/archive-test"
            (work/"lock-state.json").write_text('{"owner":null,"generation":0}')
            git(work,"add","lock-state.json")
            git(work,"commit","-m","Initialize lock")
            git(work,"push","origin","HEAD:"+LOCK_REF)
            git(work,"reset","--hard","HEAD~1")
            nhl=root/"nhl"
            git(root,"clone","--branch",LOCK_REF.split("/")[-1],str(remote),str(nhl))
            git(nhl,"config","user.name","Offline test")
            git(nhl,"config","user.email","test@example.invalid")
            n=GitBackend(nhl)
            b=GitBackend(work)
            response=Mock(status_code=200)
            response.json.return_value=[{"fixtureId":"synthetic"}]
            def nhl_save():
                self.assertEqual(n.read()[1]["owner"],"nhl")
                git(nhl,"add","data")
                git(nhl,"commit","-m","Archive NHL")
                git(nhl,"push","origin","HEAD:refs/heads/nhl-archive-test")
                return git(remote,"rev-parse","refs/heads/nhl-archive-test")==git(nhl,"rev-parse","HEAD")
            with patch("builtins.print"):
                self.assertEqual(rehearse_nhl(n,"nhl",lambda:rehearse(SOURCE,nhl,response)["success"],nhl_save),(True,"completed"))
            self.assertEqual(b.read()[1],{"owner":None,"generation":2})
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
                self.assertEqual(b.read()[1]["owner"],"football")
                events.append("reserve")
            def finalize():
                self.assertEqual(b.read()[1]["owner"],"football")
                result=process(archive,archive/"market.json",[(f"1-1/{i}",g) for i,g in enumerate(groups,1)])
                self.assertEqual(result["added"],4)
                head=persist(work)
                self.assertEqual(git(remote,"rev-parse",REF),head)
                for p in archive.rglob("*.json"):
                    self.assertEqual(json.loads(git(remote,"show",head+":"+str(p.relative_to(work)))),json.loads(p.read_text()))
                return True
            with patch.dict("os.environ",{"GITHUB_RUN_ID":"1","GITHUB_RUN_ATTEMPT":"1","ODDSPAPI_API_KEY":"fake"}), patch.object(guard,"priority_check",return_value=(True,"ok")), patch.object(guard,"preflight",side_effect=lambda observation: (observation.update({"request_count":100}) or (True,"ok",start,11))), patch.object(guard,"persist_reservation",side_effect=reserve), patch.object(guard,"parse_account",return_value={"request_limit":250,"request_count":100}), patch.object(guard,"datetime") as clock, patch.object(collector.requests,"get",side_effect=[Mock(status_code=200)]+responses) as get, patch.object(collector,"utc",return_value="2026-12-10T12:00:00Z"), patch.object(collector.time,"sleep"), patch.object(collector.Path,"write_text",autospec=True), patch("builtins.print"):
                clock.now.return_value=now
                self.assertEqual(collect_locked(b,"football",archive,guard.execute,finalize),(True,"collected"))
                self.assertEqual(get.call_count,3)
            self.assertEqual(events,["reserve"])
            self.assertEqual(b.read()[1],{"owner":None,"generation":4})
