import copy
import json
import unittest
from datetime import datetime, date, time, timedelta
from pathlib import Path
from football_regular_admission import *
from football_regular_execute import run_regular

def at(day=SLOTS[0], hour=12, minute=3, second=0):
    return datetime.combine(date.fromisoformat(day), time(hour, minute, second), ZONE)

def policy():
    # Synthetic conditions: NOT a real account observation or user approval.
    p = json.loads((Path(__file__).parent.parent / POLICY_PATH).read_text())
    proof = dict(source="verified_unmetered_account_observation",
        previous_ledger_blob_sha=OLD_LEDGER_SHA, previous_reserved=28,
        previous_account_floor=OLD_ACCOUNT_FLOOR, old_valid_from=OLD_VALID_FROM,
        new_valid_from="2026-12-27T20:57:41+00:00", observed_at="2026-12-28T07:00:00+00:00",
        request_count=3, request_limit=250, valid_until=None,
        football_new_cycle_history_verified_empty=True)
    p.update(approved=True, approved_at="2026-12-28T08:00:00+00:00",
        subscription_valid_from=proof["new_valid_from"], reset_evidence=proof)
    return p

def event(day=SLOTS[0], number=20):
    return {"repository":{"full_name":REPO}, "action":"opened", "sender":{"id":OWNER},
            "issue":{"number":number,"user":{"id":OWNER},"title":PREFIX+day,"body":BODY,
                     "created_at":at(day,12,2).isoformat()}}

def ctx():
    return dict(event_name="issues",ref="refs/heads/main",run_attempt="1",repository=REPO)

def account(p, used=10):
    return dict(valid_from=p["subscription_valid_from"],valid_until=None,
                request_count=used,request_limit=250,is_active=True)

class Admission(unittest.TestCase):
    def setUp(self):
        self.p, self.e, self.c, self.t = policy(),event(),ctx(),at()
        self.ledger = initial_ledger(self.p)
    def signal(self, t=None, e=None, c=None, p=None):
        return check_signal(t or self.t,e or self.e,c or self.c,p or self.p)[0]
    def test_inactive_policy(self):
        disabled = {**self.p, "approved": False, "approved_at": None, "reset_evidence": None}
        self.assertFalse(policy_ok(disabled))
        with self.assertRaises(ValueError): initial_ledger(disabled)
    def test_reset_proof(self):
        good=self.p["reset_evidence"]
        self.assertTrue(reset_evidence_ok(good))
        for k,v in (("new_valid_from",OLD_VALID_FROM),("new_valid_from","2026-12-28T00:00:00Z"),
                    ("request_count",OLD_ACCOUNT_FLOOR),("request_count",True),("request_count",-1),("request_limit",249),
                    ("valid_until","2027-01-27T00:00:00Z"),("previous_reserved",26),
                    ("football_new_cycle_history_verified_empty",False),("previous_ledger_blob_sha","x"),
                    ("observed_at","2026-12-26T00:00:00Z"),("source","user_dashboard_only")):
            with self.subTest(field=k,value=v):
                self.assertFalse(reset_evidence_ok({**good,k:v}))
    def test_policy_scope(self):
        self.assertTrue(policy_ok(self.p))
        for k,v in (("approved",False),("approved_at","2026-12-26T10:00:00Z"),("reset_evidence",None),
                    ("subscription_valid_from",OLD_VALID_FROM),("max_reserved",30),("max_reserved",True),
                    ("slots",list(SLOTS)+["2027-01-26"]),("expires_before","2027-02-27"),("buffer",0),
                    ("nhl_daily_reserve",0),("require_shared_lock",False),("require_nhl_priority",False),
                    ("window",["12:00","12:30"])):
            with self.subTest(field=k):
                self.assertFalse(policy_ok({**self.p,k:v}))
    def test_signal_boundaries(self):
        for h,m,s,ok in ((12,1,59,False),(12,2,0,True),(12,14,59,True),(12,15,0,False),(13,0,0,False)):
            with self.subTest(h=h,m=m,s=s): self.assertEqual(self.signal(at(SLOTS[0],h,m,s)),ok)
        self.assertFalse(self.signal(at("2026-12-27"),event("2026-12-27")))
        self.assertFalse(self.signal(at("2027-01-27"),event("2027-01-27")))
        self.assertFalse(self.signal(self.t.replace(tzinfo=None)))
    def test_signal_auth_and_replay(self):
        for k,v in (("event_name","workflow_dispatch"),("ref","refs/heads/test"),("run_attempt","2"),("repository","other")):
            with self.subTest(field=k): self.assertFalse(self.signal(c={**self.c,k:v}))
        for k,v in (("title",PREFIX+"2026-12-31"),("body",BODY+"."),("number",True),
                    ("user",{"id":123}),("created_at",at(SLOTS[0],12,1,59).isoformat()),
                    ("created_at",at(SLOTS[0],12,4).isoformat())):
            e=copy.deepcopy(self.e); e["issue"][k]=v
            with self.subTest(field=k): self.assertFalse(self.signal(e=e))
        self.assertFalse(self.signal(e={**self.e,"sender":{"id":123}}))
        self.assertFalse(self.signal(e={**self.e,"action":"reopened"}))
    def test_account(self):
        a=account(self.p)
        self.assertTrue(check_account(self.t,self.t,a,self.ledger,self.p)[0])
        for k,v in (("valid_from",OLD_VALID_FROM),("valid_until","2027-01-27T00:00:00Z"),
                    ("is_active",False),("request_limit",251),("request_count",2),("request_count",True),
                    ("request_count",41)):
            with self.subTest(field=k,value=v):
                self.assertFalse(check_account(self.t,self.t,{**a,k:v},self.ledger,self.p)[0])
        self.assertFalse(check_account(self.t,self.t-timedelta(seconds=301),a,self.ledger,self.p)[0])
        self.assertFalse(check_account(self.t,self.t+timedelta(seconds=1),a,self.ledger,self.p)[0])
    def test_ledger_rejects_old_and_unconfirmed(self):
        for k,v in (("cycle_start","2026-11-27"),("baseline_reserved",28),("reset_confirmed",False),
                    ("status","conservative_pilot_verified"),("account_floor",0),("reset_evidence_sha256","x")):
            with self.subTest(field=k):
                self.assertFalse(check_before_reservation(self.t,self.e,self.c,self.p,{**self.ledger,k:v},"100-1",True)[0])
        self.assertFalse(check_before_reservation(self.t,self.e,self.c,self.p,self.ledger,"100-1",False)[0])
    def test_all_slots_and_cap(self):
        ledger=self.ledger
        for i,day in enumerate(SLOTS):
            now=at(day); e=event(day,20+i); a=account(self.p,10+2*i)
            ledger=proposed_reservation(now,e,self.c,self.p,ledger,f"{100+i}-1",True,a,now)
            self.assertEqual(ledger_state(ledger,self.p)[0],2*(i+1))
            self.assertFalse(check_before_reservation(now,e,self.c,self.p,ledger,f"{1000+i}-1",True)[0])
        self.assertEqual(ledger_state(ledger,self.p)[0],16)
        self.assertFalse(check_before_reservation(at("2027-01-26"),event("2027-01-26"),self.c,self.p,ledger,"999-1",True)[0])
    def test_repeat_and_decreasing_floor(self):
        a=account(self.p)
        old=proposed_reservation(self.t,self.e,self.c,self.p,self.ledger,"100-1",True,a,self.t)
        next_time=at(SLOTS[1]); next_event=event(SLOTS[1],21)
        self.assertFalse(check_before_reservation(next_time,next_event,self.c,self.p,old,"100-1",True)[0])
        self.assertFalse(check_before_reservation(next_time,event(SLOTS[1],20),self.c,self.p,old,"101-1",True)[0])
        self.assertFalse(check_account(next_time,next_time,account(self.p,9),old,self.p)[0])

class Executor(unittest.TestCase):
    def setUp(self):
        self.p=policy();self.e=event();self.c=ctx();self.t=at();self.ledger=initial_ledger(self.p)
        self.owner=True;self.priority=(True,"clear");self.observations=[];self.ops=[]
        self.reserve_result=True; self.readback=True; self.delay_second=False; self.second_busy=False;self.third=False
    def observe(self):
        self.ops.append("account")
        return (self.observations.pop(0) if self.observations else account(self.p)),self.t
    def persist(self, expected, proposal):
        self.ops.append("reserve")
        self.assertEqual(self.ledger,expected)
        if self.reserve_result and self.readback: self.ledger=copy.deepcopy(proposal)
        return self.reserve_result
    def collector(self, archive_root, before_request):
        for i in range(2):
            if i==1 and self.delay_second: self.t=at(SLOTS[0],12,15)
            if i==1 and self.second_busy: self.priority=(False,"nhl_busy")
            if not before_request(): raise RuntimeError("request_blocked")
            self.ops.append("odds")
        if self.third: self.assertFalse(before_request())
    def run_it(self, **override):
        args=dict(activate=True,event=self.e,context=self.c,policy=self.p,run_id="100-1",
            now=lambda:self.t,verify_owner=lambda:self.owner,priority_check=lambda:self.priority,
            read_ledger=lambda:copy.deepcopy(self.ledger),observe=self.observe,persist=self.persist,
            collector=self.collector,archive_root=Path("unused"))
        return run_regular(**{**args,**override})
    def test_success_and_third_rejected(self):
        self.third=True
        self.assertEqual(self.run_it(),(True,"collected"))
        self.assertEqual(self.ops,["account","reserve","account","odds","odds"])
        self.assertEqual(ledger_state(self.ledger,self.p)[0],2)
    def test_disabled_no_side_effects(self):
        self.assertFalse(self.run_it(activate=False)[0]); self.assertEqual(self.ops,[])
    def test_missing_approval_no_side_effects(self):
        self.p["approved"]=False
        self.assertFalse(self.run_it()[0]); self.assertEqual(self.ops,[])
    def test_busy_or_unverified_lock_no_account(self):
        self.owner=False
        self.assertFalse(self.run_it()[0]); self.assertEqual(self.ops,[])
        self.owner=True;self.priority=(False,"unknown")
        self.assertFalse(self.run_it()[0]); self.assertEqual(self.ops,[])
    def test_reservation_conflict_stops(self):
        self.reserve_result=False
        self.assertFalse(self.run_it()[0]); self.assertEqual(self.ops,["account","reserve"])
    def test_readback_mismatch_stops(self):
        self.readback=False
        self.assertFalse(self.run_it()[0]); self.assertEqual(self.ops,["account","reserve"])
    def test_post_reservation_account_drift(self):
        self.observations=[account(self.p,10),account(self.p,11)]
        self.assertFalse(self.run_it()[0]);self.assertEqual(self.ops,["account","reserve","account"])
        self.assertEqual(ledger_state(self.ledger,self.p)[0],2)
    def test_late_second_request(self):
        self.delay_second=True
        with self.assertRaisesRegex(RuntimeError,"request_blocked"): self.run_it()
        self.assertEqual(self.ops.count("odds"),1)
        self.assertEqual(ledger_state(self.ledger,self.p)[0],2)
    def test_nhl_priority_blocks_second(self):
        self.second_busy=True
        with self.assertRaisesRegex(RuntimeError,"request_blocked"): self.run_it()
        self.assertEqual(self.ops.count("odds"),1)
    def test_duplicate_after_success_no_account(self):
        self.assertTrue(self.run_it()[0])
        self.ops.clear()
        self.assertFalse(self.run_it()[0]); self.assertEqual(self.ops,[])

if __name__ == "__main__":
    unittest.main()
