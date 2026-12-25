import copy, datetime as dt, unittest, tempfile, pathlib
from engine import *
from integrated import build,validate,reserve_doc,confirm_doc,assert_deadline
from ledger import Ledger,ZERO
from reporting import freeze_day, report

AT="2026-12-25T19:40:00+00:00"

def receipt(at=AT):return {"server_utc":at,"status":200}
def data(n=200,days=20):
    locks=[];out=[]; plans=[]
    fixed=predict({m:[2.9 if m==MODELS[0] else 2.8,2.4] for m in MODELS},{m:[2.5,2.8 if m==MODELS[0] else 3.2] for m in MODELS})
    for i in range(n):
        day=i%days; # evenly distribute then order below
        start=when("2027-01-03T00:00:00Z")+dt.timedelta(days=day,hours=i//days/2)
        f={"id":9_900_010_000+i,"home":"TEST_A","away":"TEST_B","gameType":2,"state":"FUT","start":start.isoformat(),"earliest_start":start.isoformat(),"date":start.date().isoformat()}
        first=when("2027-01-03T00:00:00Z")+dt.timedelta(days=day)
        l={"scope":"TEST_ONLY","fixture":f,"confirmed_at":(first-dt.timedelta(hours=2)).isoformat(),"prediction":fixed,"prediction_sha256":sha(canonical(fixed))}
        r=dict(f,state="OFF",periods=[{"number":j,"type":"REG","hg":int((i+j)%3!=0),"ag":int((i*3+j)%5!=0)} for j in (1,2,3)])
        locks.append(l)
        out.append({"scope":"TEST_ONLY","id":f["id"],"state":"SCORED","accepted_at":(start+dt.timedelta(hours=4)).isoformat(),"lock_sha256":sha(canonical(l)),"result":r,"result_sha256":sha(canonical(r))})
    locks.sort(key=lambda l:(l["fixture"]["start"],l["fixture"]["id"]));out.sort(key=lambda o:(o["accepted_at"],o["id"]))
    for d in sorted({l["fixture"]["date"] for l in locks}):
        day=[l for l in locks if l["fixture"]["date"]==d]
        first=day[0]["fixture"]["start"];cutoff=(when(first)-dt.timedelta(hours=1,minutes=1)).isoformat()
        plans.append(freeze_day(locks,d,cutoff,first))
    return locks,plans,out

class IntegratedTests(unittest.TestCase):
    def setUp(self):self.b=build(AT);self.r=reserve_doc(self.b,AT)
    def test_valid(self):self.assertEqual(len(validate(self.b,AT)["windows"]["TEST_A"]),30)
    def test_raw_changed(self):
        next(iter(self.b["raw_receipts"].values()))["official"]["teams"][0]["goals"]+=1
        with self.assertRaises(ValueError):validate(self.b,AT)
    def test_raw_missing(self):
        self.b["raw_receipts"].pop(next(iter(self.b["raw_receipts"])))
        with self.assertRaises(ValueError):validate(self.b,AT)
    def test_prediction_changed(self):
        self.b["envelope"]["prediction_sha256"]="0"*64
        with self.assertRaises(ValueError):validate(self.b,AT)
    def test_real_id(self):
        self.b["envelope"]["fixture"]["id"]=2026020601
        with self.assertRaises(ValueError):validate(self.b,AT)
    def test_confirmation(self):
        e={k:receipt() for k in ("publish","readback","ref")};e["sha256"]=sha(canonical(self.r))
        self.assertEqual(confirm_doc(self.r,e)["kind"],"CONFIRM")
    def test_wrong_readback(self):
        e={k:receipt() for k in ("publish","readback","ref")};e["sha256"]="0"*64
        with self.assertRaises(ValueError):confirm_doc(self.r,e)
    def test_clock_reversal(self):
        e={k:receipt() for k in ("publish","readback","ref")};e["sha256"]=sha(canonical(self.r));e["publish"]["server_utc"]=(when(AT)+dt.timedelta(seconds=1)).isoformat()
        with self.assertRaises(ValueError):confirm_doc(self.r,e)
    def test_late_margin(self):
        t=(when(AT)+dt.timedelta(minutes=59,seconds=1)).isoformat()
        with self.assertRaisesRegex(ValueError,"61-minute"):assert_deadline(t,self.r)
    def test_local_settle_after_simulated_clock(self):
        # virtual result time; no real fixture or future observation claim
        e=self.b["envelope"]; f=e["fixture"]; at=(when(f["start"])+dt.timedelta(hours=4)).isoformat()
        with tempfile.TemporaryDirectory() as d:
            l=Ledger(pathlib.Path(d)/"test_only_integration.sqlite")
            r=l.reserve(e,AT,ZERO)
            c=l.confirm(f["id"],{"scope":"TEST_ONLY","readback_at":AT,"reserve_hash":r["head"],"readback_sha256":r["payload_sha256"]},r["head"])
            off=dict(f,state="OFF");s=l.observe_schedule(off,{"scope":"TEST_ONLY","seen_at":at,"sha256":sha(canonical(off))},c["head"])
            res=dict(off,periods=[{"number":i,"type":"REG","hg":1,"ag":1 if i<3 else 0} for i in (1,2,3)])
            l.settle(res,{"scope":"TEST_ONLY","seen_at":at,"sha256":sha(canonical(res))},s["head"])
            self.assertEqual(l.snapshot()["scored"],1)
class ReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.l,cls.p,cls.o=data()
    def test_99(self):
        r=report(self.l,self.p,self.o[:99]);self.assertIsNone(r["interim"]);self.assertIsNone(r["final"]);self.assertTrue(r["stop_new"])
    def test_100(self):
        r=report(self.l,self.p,self.o[:100]);self.assertEqual(r["interim"]["n"],100);self.assertIsNone(r["final"])
    def test_199(self):
        r=report(self.l,self.p,self.o[:199],deadline=True);self.assertEqual(r["final"]["status"],"INCOMPLETE");self.assertIsNone(r["final"]["bootstrap_95"])
    def test_200(self):
        r=report(self.l,self.p,self.o);self.assertEqual(r["final"]["status"],"FINAL_200")
        self.assertEqual(r["scored"],200);self.assertEqual(len(r["final"]["bootstrap_95"]),2);self.assertFalse(r["final"]["automatic_winner"])
        self.assertEqual(r["final"]["bootstrap_95"],report(self.l,self.p,self.o)["final"]["bootstrap_95"])
    def test_interim_stable(self):
        self.assertEqual(report(self.l,self.p,self.o[:100])["interim"],report(self.l,self.p,self.o)["interim"])
    def test_hold_group_no_regroup(self):
        oo=copy.deepcopy(self.o); target=oo[0];target["state"]="HOLD";target["reason"]="synthetic cancel"
        r=report(self.l,self.p,oo,deadline=True)
        self.assertEqual((r["reserved"],r["scored"],r["hold"]),(200,199,1))
        self.assertEqual(r["final"]["status"],"INCOMPLETE")
        for size in (2,3,4):
            g=r["current"]["groups"][str(size)];self.assertEqual(g["incomplete"],1)
            self.assertIn(target["id"],g["incomplete_groups"][0]["missing"])
    def test_duplicate_outcome(self):
        with self.assertRaises(ValueError):report(self.l,self.p,self.o+[self.o[-1]])
    def test_duplicate_lock(self):
        with self.assertRaises(ValueError):report(self.l+[self.l[-1]],self.p,self.o)
    def test_plan_changed(self):
        p=copy.deepcopy(self.p);p[0]["groups"]["2"]["groups"][0].reverse()
        with self.assertRaises(ValueError):report(self.l,p,self.o)
    def test_late_plan(self):
        p=self.p[0]
        with self.assertRaises(ValueError):freeze_day(self.l,p["date"],p["first_official_start"],p["first_official_start"])
    def test_late_confirmed_not_added(self):
        ls,_,_=data(5,1); f=ls[-1]["fixture"]; first=ls[0]["fixture"]["start"];cut=(when(first)-dt.timedelta(minutes=61)).isoformat()
        ls[-1]["confirmed_at"]=(when(first)+dt.timedelta(minutes=1)).isoformat()
        p=freeze_day(ls,f["date"],cut,first)
        self.assertNotIn(f["id"],p["ids"])
    def test_calibration(self):
        r=report(self.l,self.p,self.o)["final"]
        for m in MODELS:
            b=r["calibration"][m];self.assertEqual(sum(v["n"] for v in b),200)
            self.assertAlmostEqual(sum(v["n"]*(v["observed_x"] or 0) for v in b)/200,r["actualX"])
    def test_sparse_days(self):
        l,p,o=data(200,19);r=report(l,p,o);self.assertIsNone(r["final"]["bootstrap_95"])
    def test_result_changed(self):
        o=copy.deepcopy(self.o);o[0]["result"]["periods"][0]["hg"]+=1
        with self.assertRaises(ValueError):report(self.l,self.p,o)
    def test_earlier_start(self):
        o=copy.deepcopy(self.o);r=o[0]["result"];r["earliest_start"]=(when(r["start"])-dt.timedelta(hours=3)).isoformat();o[0]["result_sha256"]=sha(canonical(r))
        with self.assertRaises(ValueError):report(self.l,self.p,o)
    def test_ot_rejected(self):
        o=copy.deepcopy(self.o);r=o[0]["result"];r["periods"].append({"number":4,"type":"OT","hg":1,"ag":0});o[0]["result_sha256"]=sha(canonical(r))
        with self.assertRaises(ValueError):report(self.l,self.p,o)
if __name__=="__main__":unittest.main()
