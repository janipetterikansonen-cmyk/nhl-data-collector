import unittest
from unittest.mock import patch
import football_fixture_probe as p

class FixtureTests(unittest.TestCase):
    def test_selection(self):
        def row(fid,league=17,**kw):
            return dict({"fixtureId":fid,"sportId":10,"statusId":2,"hasOdds":True,"tournamentId":league,"participant1Name":"A","participant2Name":"B","startTime":"2026-11-28T15:00:00Z","trueStartTime":"2026-11-28T15:01:00Z"},**kw)
        rows=[row("b"),row("a"),row("c"),row("a"),row("d",18),row("e",35),row("f",34,statusId=1),row("g",8,hasOdds=False),row("h",23,sportId=15),row("i",34,startTime="2026-12-03T15:00:00Z")]
        self.assertEqual([x["fixtureId"] for x in p.select(rows)],["a","b","d","g","e"])
    def test_blocked(self):
        with patch.object(p,"get") as get, patch.object(p.Path,"write_text"), patch("builtins.print"):
            with self.assertRaises(SystemExit): p.main()
            get.assert_not_called()

    def test_authorization(self):
        from datetime import date
        from unittest.mock import Mock
        start=date(2026,11,27)
        now=p.datetime(2026,12,9,22,0,tzinfo=p.ZONE)
        for mode in ("disabled","denied","save_failure","account_failure","wrong_limit","low_balance","success"):
            with self.subTest(mode=mode), patch.dict(p.os.environ,{"GITHUB_RUN_ID":"123","GITHUB_RUN_ATTEMPT":"1"}), patch.object(p,"preflight",return_value=(mode!="denied","ledger_audit_pending",start,11)) as pre, patch.object(p,"persist_reservation") as save, patch.object(p,"get") as get, patch.object(p,"parse_account",return_value={"request_limit":249 if mode=="wrong_limit" else 250,"request_count":240 if mode=="low_balance" else 75}), patch.object(p.time,"sleep"), patch.object(p,"datetime") as dt:
                dt.now.return_value=now
                if mode=="save_failure": save.side_effect=RuntimeError("push_failed")
                if mode=="account_failure": get.side_effect=RuntimeError("http_429")
                if mode in ("save_failure","account_failure"):
                    with self.assertRaises(RuntimeError): p.authorize(True)
                else:
                    allowed,reason=p.authorize(mode!="disabled")
                    self.assertEqual(allowed,mode=="success")
                if mode=="disabled": pre.assert_not_called()
                if mode in ("disabled","denied"): save.assert_not_called()
                if mode in ("disabled","denied","save_failure"): get.assert_not_called()
                else: get.assert_called_once_with("account")

    def test_discovery(self):
        with patch.object(p,"authorize",return_value=(True,"within_budget")), patch.object(p.time,"sleep"), patch.object(p,"get",return_value=[]) as get:
            report=p.discover(True)
            self.assertEqual(report["fixture_attempts"],1)
            self.assertEqual(report["candidate_count"],0)
            get.assert_called_once_with("fixtures",sportId=10,**{"from":p.START,"to":p.END},statusId=2,language="en")
