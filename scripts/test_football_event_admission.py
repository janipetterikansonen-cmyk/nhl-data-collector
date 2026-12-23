"""Offline-only. Synthetic dates, ledger and account; no external I/O."""
import copy
import json
import os
import sys
import types
import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch, Mock
from football_event_admission import check_signal, check_ledger, REPO, OWNER, BODY
from football_quota_guard import ZONE
from football_conservative_policy import VALID_FROM

NOW = datetime(2026,12,24,12,5,tzinfo=ZONE)
CTX = {"event_name":"issues", "ref":"refs/heads/main", "run_attempt":"1", "repository":REPO}
EV = {"action":"opened","repository":{"full_name":REPO},"sender":{"id":OWNER},
      "issue":{"number":808,"user":{"id":OWNER},"title":"Football approved collection 2026-12-24",
               "body":BODY,"created_at":"2026-12-24T10:04:30Z"}}
POL = {"approved":True,"cycle_start":"2026-11-27","expires_before":"2026-12-27",
       "approved_at":"2026-12-23T12:00:00+02:00","slots":["2026-12-24","2026-12-26"],
       "baseline_total":26,"baseline_run_ids":["49260453451-1"],"max_additional_reserved":4}
LEDGER = {"status":"conservative_pilot_verified","cycle_start":"2026-11-27","baseline_reserved":24,
          "account_floor":98,"reservations":[{"run_id":"49260453451-1","reserved":2,"reserved_at":"2026-12-14T10:01:52Z"}]}
ACC = {"valid_from":VALID_FROM,"valid_until":None,"request_count":120,"request_limit":250}
RID = "123456-1"

class GateTests(unittest.TestCase):
    def signal(self, *, now=NOW, ev=EV, ctx=CTX, policy=POL):
        return check_signal(now,ev,ctx,policy)
    def ledger(self, *, now=NOW, ev=EV, ctx=CTX, policy=POL, ledger=LEDGER, rid=RID, lock=True):
        return check_ledger(now,ev,ctx,policy,ledger,rid,lock)
    def test_allowed(self):
        self.assertEqual(self.ledger(),(True,"event_ledger_clear"))
    def test_disabled_default(self):
        p=json.loads((Path(__file__).parent.parent/"data/football/event-pilot-approval.json").read_text())
        self.assertEqual(self.signal(policy=p),(False,"event_pilot_disabled"))
    def test_unauthorized_sender(self):
        self.assertFalse(self.signal(ev={**EV,"sender":{"id":999}})[0])
    def test_unauthorized_issue_author(self):
        self.assertFalse(self.signal(ev={**EV,"issue":{**EV["issue"],"user":{"id":999}}})[0])
    def test_wrong_title(self):
        self.assertFalse(self.signal(ev={**EV,"issue":{**EV["issue"],"title":"Football event probe NO_CREDIT scheduled 2026-12-23"}})[0])
    def test_wrong_body(self):
        self.assertFalse(self.signal(ev={**EV,"issue":{**EV["issue"],"body":"injected"}})[0])
    def test_wrong_action(self):
        self.assertFalse(self.signal(ev={**EV,"action":"edited"})[0])
    def test_wrong_repo(self):
        self.assertFalse(self.signal(ctx={**CTX,"repository":"elsewhere/test"})[0])
    def test_forged_payload_repo(self):
        self.assertFalse(self.signal(ev={**EV,"repository":{"full_name":"other/repo"}})[0])
    def test_wrong_ref(self):
        self.assertFalse(self.signal(ctx={**CTX,"ref":"refs/heads/other"})[0])
    def test_retry(self):
        self.assertFalse(self.signal(ctx={**CTX,"run_attempt":"2"})[0])
    def test_wrong_event(self):
        self.assertFalse(self.signal(ctx={**CTX,"event_name":"schedule"})[0])
    def test_early(self):
        self.assertFalse(self.signal(now=NOW.replace(minute=1))[0])
    def test_late(self):
        self.assertFalse(self.signal(now=NOW.replace(minute=15))[0])
    def test_future_issue(self):
        self.assertFalse(self.signal(ev={**EV,"issue":{**EV["issue"],"created_at":"2026-12-24T10:06:00Z"}})[0])
    def test_stale_issue(self):
        self.assertFalse(self.signal(ev={**EV,"issue":{**EV["issue"],"created_at":"2026-12-23T10:04:30Z"}})[0])
    def test_early_issue(self):
        self.assertFalse(self.signal(ev={**EV,"issue":{**EV["issue"],"created_at":"2026-12-24T10:01:59Z"}})[0])
    def test_start_boundary(self):
        e={**EV,"issue":{**EV["issue"],"created_at":"2026-12-24T10:02:00Z"}}
        self.assertTrue(self.signal(now=NOW.replace(minute=2),ev=e)[0])
    def test_end_boundary(self):
        self.assertTrue(self.signal(now=NOW.replace(minute=14,second=59))[0])
    def test_expired_cycle(self):
        self.assertFalse(self.signal(now=NOW.replace(day=27))[0])
    def test_unapproved_slot(self):
        self.assertFalse(self.signal(policy={**POL,"slots":["2026-12-25","2026-12-26"]})[0])
    def test_approval_after_slot(self):
        self.assertFalse(self.signal(policy={**POL,"approved_at":"2026-12-24T12:04:00+02:00"})[0])
    def test_lock_unverified(self):
        self.assertFalse(self.ledger(lock=False)[0])
    def test_budget_mismatch(self):
        self.assertFalse(self.signal(policy={**POL,"max_additional_reserved":2})[0])
    def test_cap_30(self):
        lg=copy.deepcopy(LEDGER)
        lg["reservations"] += [{"run_id":"a-1","reserved":2,"reserved_at":"2026-12-21T10:04:00Z"},{"run_id":"b-1","reserved":2,"reserved_at":"2026-12-22T10:04:00Z"}]
        self.assertFalse(self.ledger(ledger=lg)[0])
    def test_same_day_replay(self):
        lg=copy.deepcopy(LEDGER)
        lg["reservations"] += [{"run_id":"a-1","reserved":2,"reserved_at":"2026-12-24T10:03:00Z"}]
        self.assertFalse(self.ledger(ledger=lg)[0])
    def test_same_run_replay(self):
        self.assertFalse(self.ledger(rid="49260453451-1")[0])
    def test_wrong_cycle(self):
        self.assertFalse(self.ledger(ledger={**LEDGER,"cycle_start":"2026-12-27"})[0])
    def test_baseline_reservation_missing(self):
        lg=copy.deepcopy(LEDGER); lg["reservations"][0]["run_id"]="unexpected-1"
        self.assertFalse(self.ledger(ledger=lg)[0])
    def test_unapproved_additional_reservation(self):
        lg=copy.deepcopy(LEDGER)
        lg["reservations"] += [{"run_id":"unexpected-1","reserved":2,"reserved_at":"2026-12-25T10:03:00Z"}]
        self.assertFalse(self.ledger(ledger=lg)[0])
    def test_bad_ledger(self):
        self.assertFalse(self.ledger(ledger={**LEDGER,"reservations":[{}]})[0])
    def test_missing_earlier_slot_does_not_block_second(self):
        later=NOW.replace(day=26)
        ev=copy.deepcopy(EV)
        ev["issue"].update(title="Football approved collection 2026-12-26",created_at="2026-12-26T10:04:30Z")
        self.assertTrue(self.ledger(now=later,ev=ev)[0])
    def test_prior_slot_reserved_allows_second(self):
        later=NOW.replace(day=26)
        ev=copy.deepcopy(EV)
        ev["issue"].update(title="Football approved collection 2026-12-26",created_at="2026-12-26T10:04:30Z")
        lg=copy.deepcopy(LEDGER)
        lg["reservations"] += [{"run_id":"a-1","reserved":2,"reserved_at":"2026-12-24T10:03:00Z"}]
        self.assertTrue(self.ledger(now=later,ev=ev,ledger=lg)[0])

# Stub all live dependencies before importing the integration candidate.
for name, attrs in {
    "requests":{"get":Mock(side_effect=AssertionError("network forbidden"))},
    "football_account_probe":{"parse_account":Mock(side_effect=AssertionError("network forbidden"))},
    "football_guarded_pilot":{"priority_check":Mock(),"account_continuity":Mock()},
    "football_oddspapi_pilot":{"main":Mock(side_effect=AssertionError("real collector forbidden"))},
}.items():
    mod=types.ModuleType(name)
    for k,v in attrs.items(): setattr(mod,k,v)
    sys.modules[name]=mod
import football_conservative_execute as ex

class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        p=Path(self.temp.name)/"ledger.json"
        p.write_text(json.dumps(LEDGER))
        self.overrides=patch.multiple(ex, LEDGER=str(p), datetime=Mock(),
            observe=Mock(return_value=(ACC,NOW)), priority_check=Mock(return_value=(True,"ok")),
            account_continuity=Mock(return_value=True), persist_reservation=Mock(), collect=Mock())
        self.overrides.start()
        self.addCleanup(self.overrides.stop)
        ex.datetime.now.return_value=NOW
        self.env=patch.dict(os.environ,{"GITHUB_RUN_ID":"123456","GITHUB_RUN_ATTEMPT":"1"})
        self.env.start(); self.addCleanup(self.env.stop)
    def invoke(self, policy=POL, owner=lambda: True):
        return ex.execute_conservative(activate=True, approved=True, lock_verified=True,
            verify_owner=owner,event_gate=(EV,CTX,policy))
    def no_live(self):
        ex.observe.assert_not_called(); ex.persist_reservation.assert_not_called(); ex.collect.assert_not_called()
    def test_disabled_blocks_before_observation(self):
        self.assertFalse(self.invoke({**POL,"approved":False})[0]); self.no_live()
    def test_unverified_owner_blocks_before_observation(self):
        self.assertFalse(self.invoke(owner=lambda:False)[0]); self.no_live()
    def test_nhl_priority_blocks_before_observation(self):
        ex.priority_check.return_value=(False,"nhl_busy_or_unknown")
        self.assertFalse(self.invoke()[0]); self.no_live()
    def test_mock_success_only(self):
        self.assertEqual(self.invoke(),(True,"collected"))
        self.assertEqual(ex.observe.call_count,2); ex.persist_reservation.assert_called_once(); ex.collect.assert_called_once()
        self.assertEqual(ex.persist_reservation.call_args.args[-1],26)
    def test_per_request_window_recheck(self):
        def fake_collect(**kw):
            callback=kw["before_request"]
            self.assertTrue(callback())
            ex.datetime.now.return_value=NOW.replace(minute=15)
            self.assertFalse(callback())
        ex.collect.side_effect=fake_collect
        self.assertTrue(self.invoke()[0])
    def test_per_request_lock_recheck(self):
        owner=Mock(return_value=True)
        def fake_collect(**kw):
            self.assertTrue(kw["before_request"]())
            owner.return_value=False
            self.assertFalse(kw["before_request"]())
        ex.collect.side_effect=fake_collect
        self.assertTrue(self.invoke(owner=owner)[0])
    def test_per_request_nhl_priority_recheck(self):
        def fake_collect(**kw):
            self.assertTrue(kw["before_request"]())
            ex.priority_check.return_value=(False,"busy")
            self.assertFalse(kw["before_request"]())
        ex.collect.side_effect=fake_collect
        self.assertTrue(self.invoke()[0])
    def test_account_floor_blocks(self):
        ex.observe.return_value=({**ACC,"request_count":97},NOW)
        self.assertFalse(self.invoke()[0]); ex.persist_reservation.assert_not_called(); ex.collect.assert_not_called()
    def test_account_subscription_change_blocks(self):
        ex.observe.return_value=({**ACC,"valid_from":"other"},NOW)
        self.assertFalse(self.invoke()[0]); ex.persist_reservation.assert_not_called(); ex.collect.assert_not_called()
    def test_stale_observation_blocks(self):
        ex.observe.return_value=(ACC,NOW.replace(minute=0,second=0)-__import__("datetime").timedelta(seconds=1))
        self.assertFalse(self.invoke()[0]); ex.persist_reservation.assert_not_called(); ex.collect.assert_not_called()
    def test_nhl_budget_reserve_blocks(self):
        ex.observe.return_value=({**ACC,"request_count":249},NOW)
        self.assertFalse(self.invoke()[0]); ex.persist_reservation.assert_not_called(); ex.collect.assert_not_called()
    def test_reservation_failure_blocks_collector(self):
        ex.persist_reservation.side_effect=RuntimeError("stale_checkout")
        with self.assertRaises(RuntimeError): self.invoke()
        ex.collect.assert_not_called()
    def test_post_reservation_account_drift_blocks(self):
        ex.observe.side_effect=[(ACC,NOW),({**ACC,"request_count":121},NOW)]
        self.assertFalse(self.invoke()[0]); ex.persist_reservation.assert_called_once(); ex.collect.assert_not_called()
    def test_post_reservation_nhl_priority_blocks(self):
        ex.priority_check.side_effect=[(True,"ok"),(False,"busy")]
        self.assertFalse(self.invoke()[0]); ex.persist_reservation.assert_called_once(); ex.collect.assert_not_called()
    def test_post_reservation_lock_loss_blocks(self):
        owner=Mock(side_effect=[True,True,False])
        with self.assertRaises(RuntimeError): self.invoke(owner=owner)
        ex.collect.assert_not_called()
    def test_window_expires_before_reservation(self):
        ex.datetime.now.side_effect=[NOW,NOW,NOW.replace(minute=15)]
        self.assertFalse(self.invoke()[0]); ex.persist_reservation.assert_not_called(); ex.collect.assert_not_called()
    def test_window_expires_before_collect(self):
        ex.datetime.now.side_effect=[NOW,NOW,NOW,NOW,NOW,NOW.replace(minute=15)]
        self.assertFalse(self.invoke()[0]); ex.persist_reservation.assert_called_once(); ex.collect.assert_not_called()

if __name__=="__main__":
    unittest.main(verbosity=2)
