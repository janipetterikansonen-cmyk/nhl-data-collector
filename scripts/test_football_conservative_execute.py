import unittest
from unittest.mock import patch, mock_open
from datetime import datetime
import json
import football_conservative_execute as m
from football_conservative_policy import VALID_FROM
from football_quota_guard import ZONE

class ConservativeExecuteTests(unittest.TestCase):
    def test_execution_order_and_denials(self):
        now=datetime(2026,12,12,12,0,tzinfo=ZONE)
        account=dict(valid_from=VALID_FROM,valid_until=None,request_count=91,request_limit=250)
        ledger=dict(status="conservative_pilot_verified",baseline_reserved=24,cycle_start="2026-11-27",reservations=[])
        for scenario in ("success","disabled","no_lock","bad_ledger","reserve_failure","counter_drop","priority_denied"):
            with self.subTest(scenario=scenario):
                events=[]
                def observe():
                    events.append("observe")
                    return (dict(account,request_count=90) if scenario=="counter_drop" and events.count("observe")==2 else account),now
                def reserve(*args):
                    events.append("reserve")
                    if scenario=="reserve_failure": raise RuntimeError("reservation_failed")
                def collect(**kwargs): events.append("collect")
                def priority():
                    events.append("priority")
                    return (scenario!="priority_denied","priority")
                data=dict(ledger,status="pending") if scenario=="bad_ledger" else ledger
                with patch.object(m.Path,"read_text",return_value=json.dumps(data)), patch.object(m,"datetime") as clock, patch.object(m,"observe",side_effect=observe), patch.object(m,"persist_reservation",side_effect=reserve), patch.object(m,"collect",side_effect=collect), patch.object(m,"priority_check",side_effect=priority), patch.dict(m.os.environ,{"GITHUB_RUN_ID":"1","GITHUB_RUN_ATTEMPT":"1"}):
                    clock.now.return_value=now
                    args=dict(activate=scenario!="disabled",approved=True,lock_verified=scenario!="no_lock")
                    if scenario=="reserve_failure":
                        with self.assertRaises(RuntimeError): m.execute_conservative(**args)
                    else:
                        self.assertEqual(m.execute_conservative(**args)[0],scenario=="success")
                if scenario=="success":
                    self.assertEqual(events,["priority","observe","reserve","observe","priority","collect"])
                else:
                    self.assertNotIn("collect",events)
                if scenario in ("disabled","no_lock","bad_ledger"):
                    self.assertEqual(events,[])
