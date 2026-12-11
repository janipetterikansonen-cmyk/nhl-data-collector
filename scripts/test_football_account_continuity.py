import unittest
from unittest.mock import patch,Mock
from datetime import datetime
from football_quota_guard import ZONE,cycle
import football_guarded_pilot as pilot

class AccountContinuityTests(unittest.TestCase):
    def test_reset_and_period_change(self):
        now=datetime(2026,12,11,12,tzinfo=ZONE)
        start=cycle(now.date())[0]
        before={"request_limit":250,"request_count":86,"valid_from":"2026-11-27T20:57:41+00:00","valid_until":None}
        for changes in ({"request_count":0},{"request_count":85},{"valid_from":"2026-12-11T00:00:00+00:00"},{"valid_until":"2026-12-27T00:00:00+00:00"},{"request_count":86},{"request_count":87}):
            after={**before,**changes}
            expected=changes in ({"request_count":86},{"request_count":87})
            with self.subTest(changes=changes), patch.dict("os.environ",{"GITHUB_RUN_ID":"1","GITHUB_RUN_ATTEMPT":"1","ODDSPAPI_API_KEY":"fake"}), patch.object(pilot,"priority_check",return_value=(True,"ok")), patch.object(pilot,"preflight",side_effect=lambda observation:(observation.update(before) or (True,"ok",start,11))), patch.object(pilot,"persist_reservation") as save, patch.object(pilot.requests,"get",return_value=Mock(status_code=200)), patch.object(pilot,"parse_account",return_value=after), patch.object(pilot,"datetime") as clock, patch.object(pilot,"collect") as collect:
                clock.now.return_value=now
                result=pilot.execute(True)
                self.assertEqual(result,(True,"collected") if expected else (False,"account_continuity_unverified"))
                save.assert_called_once()
                self.assertEqual(collect.call_count,int(expected))
