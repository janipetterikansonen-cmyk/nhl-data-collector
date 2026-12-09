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
            with self.subTest(mode=mode), patch.dict("os.environ",{"GITHUB_RUN_ID":"1","GITHUB_RUN_ATTEMPT":"1","ODDSPAPI_API_KEY":"fake"}), patch.object(pilot,"preflight",return_value=(mode!="denied","denied",start,11)), patch.object(pilot,"persist_reservation") as save, patch.object(pilot.requests,"get") as get, patch.object(pilot,"parse_account") as parse, patch.object(pilot,"collect") as collect, patch.object(pilot,"datetime") as clock:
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
