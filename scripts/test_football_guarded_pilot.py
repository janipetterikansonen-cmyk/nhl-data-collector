import unittest
from unittest.mock import patch, Mock
from datetime import datetime
from football_quota_guard import ZONE, cycle
import football_guarded_pilot as pilot

class IntegrationTests(unittest.TestCase):
    def test_execution_paths(self):
        now=datetime(2026,12,20,12,tzinfo=ZONE)
        start=cycle(now.date())[0]
        for mode in ("success","disabled","denied","save_failure","http_failure","low_balance","wrong_limit","wrong_cycle"):
            with self.subTest(mode=mode), patch.dict("os.environ",{"GITHUB_RUN_ID":"1","GITHUB_RUN_ATTEMPT":"1","ODDSPAPI_API_KEY":"fake"}), patch.object(pilot,"priority_check",return_value=(True,"window_clear")), patch.object(pilot,"preflight",side_effect=lambda observation: (observation.update({"request_count":100}) or (mode!="denied","denied",start,11))), patch.object(pilot,"persist_reservation") as save, patch.object(pilot.requests,"get") as get, patch.object(pilot,"parse_account") as parse, patch.object(pilot,"collect") as collect, patch.object(pilot,"datetime") as clock:
                clock.now.return_value=now if mode!="wrong_cycle" else datetime(2026,12,28,12,tzinfo=ZONE)
                get.return_value=Mock(status_code=503 if mode=="http_failure" else 200)
                parse.return_value={"request_limit":249 if mode=="wrong_limit" else 250,"request_count":240 if mode=="low_balance" else 100}
                events=[]
                def saved(*args):
                    events.append("save")
                    if mode=="save_failure":
                        raise RuntimeError("save_failed")
                save.side_effect=saved
                collect.side_effect=lambda:events.append("collect")
                if mode=="save_failure":
                    with self.assertRaises(RuntimeError):
                        pilot.execute(True)
                else:
                    allowed,_=pilot.execute(mode!="disabled")
                    self.assertEqual(allowed,mode=="success")
                if mode=="success":
                    self.assertEqual(events,["save","collect"])
                else:
                    collect.assert_not_called()
                if mode in ("disabled","denied"):
                    save.assert_not_called()
                    get.assert_not_called()
                if mode=="save_failure":
                    get.assert_not_called()

    def test_priority_denial_before_preflight(self):
        with patch.object(pilot,"priority_check",return_value=(False,"nhl_busy_or_unknown")), patch.object(pilot,"preflight") as preflight:
            self.assertEqual(pilot.execute(True),(False,"nhl_busy_or_unknown"))
            preflight.assert_not_called()

    def test_priority_denial_after_reservation(self):
        now=datetime(2026,12,20,12,tzinfo=ZONE)
        start=cycle(now.date())[0]
        with patch.dict("os.environ",{"GITHUB_RUN_ID":"1","GITHUB_RUN_ATTEMPT":"1","ODDSPAPI_API_KEY":"fake"}), patch.object(pilot,"priority_check",side_effect=[(True,"window_clear"),(False,"nhl_busy_or_unknown")]), patch.object(pilot,"preflight",side_effect=lambda observation: (observation.update({"request_count":100}) or (True,"ok",start,11))), patch.object(pilot,"persist_reservation") as save, patch.object(pilot.requests,"get",return_value=Mock(status_code=200)), patch.object(pilot,"parse_account",return_value={"request_limit":250,"request_count":100}), patch.object(pilot,"datetime") as clock, patch.object(pilot,"collect") as collect:
            clock.now.return_value=now
            self.assertEqual(pilot.execute(True),(False,"nhl_busy_or_unknown"))
            save.assert_called_once()
            collect.assert_not_called()
