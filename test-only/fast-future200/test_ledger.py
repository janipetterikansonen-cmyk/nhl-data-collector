import copy, datetime as dt, json, multiprocessing as mp, pathlib, sqlite3, tempfile, unittest, os
from ledger import *
WRITE="2027-01-02T16:55:00Z"; CONFIRM="2027-01-02T17:00:00Z"
START="2027-01-02T18:00:00Z"
def fixture(n=0):
    return {"id":MOCK_MIN_ID+n,"home":"AAA","away":"BBB","start":START,"earliest_start":START,"state":"FUT","gameType":2}
def envelope(n=0):
    f=fixture(n);hist=[];schedule=[]
    for i in range(31):
        t=dt.datetime(2026,12,1,tzinfo=dt.timezone.utc)+dt.timedelta(days=i)
        sg={"id":i+1,"home":"AAA","away":"BBB","start":t.isoformat(),"off_observed_at":(t+dt.timedelta(hours=3)).isoformat(),"state":"OFF","gameType":2}
        schedule.append(sg)
        if i:
            hist.append({"id":i+1,"start":sg["start"],"state":"OFF","gameType":2,"off_observed_at":sg["off_observed_at"],"event_observed_at":(t+dt.timedelta(hours=4)).isoformat(),"event_verified":True,"goals_verified":True,"official_pbp_sha256":"a"*64,"fast_event_sha256":"b"*64,"teams":[{"team":"AAA","goals":3,"xg":3.1},{"team":"BBB","goals":2,"xg":2.2}]})
    schedule.append(f)
    wins={t:list(range(2,32)) for t in ("AAA","BBB")}
    p=predict(*(rates(t,wins[t],index_games(hist)) for t in ("AAA","BBB")))
    return {"scope":"TEST_ONLY","fixture":f,"windows":wins,"schedule":{"scope":"TEST_ONLY","complete":True,"seen_at":"2027-01-02T16:45:00Z","games":schedule,"sha256":sha(canonical(schedule))},"source":{"scope":"TEST_ONLY","published_at":"2027-01-02T16:30:00Z","run_id":"synthetic-run","code_sha256":CODE_SHA,"games":hist,"sha256":sha(canonical(hist))},"prediction_sha256":sha(canonical(p))}
def rehash(e):
    e["schedule"]["sha256"]=sha(canonical(e["schedule"]["games"]))
    e["source"]["sha256"]=sha(canonical(e["source"]["games"]))
def confirm_receipt(r,t=CONFIRM):
    return {"scope":"TEST_ONLY","readback_at":t,"reserve_hash":r["head"],"readback_sha256":r["payload_sha256"]}
def receipt(x,t):return {"scope":"TEST_ONLY","seen_at":t,"sha256":sha(canonical(x))}
def racer(path,n,head,queue,barrier):
    try:
        l=Ledger(path);e=envelope(n);barrier.wait(timeout=20)
        r=l.reserve(e,WRITE,head);queue.put(("OK",r["id"]))
    except Exception as ex:queue.put(("FAIL",str(ex)))

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=pathlib.Path(self.tmp.name)/"test_only_rehearsal.sqlite";self.l=Ledger(self.path);self.e=envelope()
    def tearDown(self):self.tmp.cleanup()
    def reserve(self,e=None,at=WRITE,expected=ZERO):return self.l.reserve(e or self.e,at,expected)
    def confirm(self,r=None,at=CONFIRM):
        r=r or self.reserve();return self.l.confirm(r["id"],confirm_receipt(r,at),r["head"])
    def off(self,c=None,f=None,t="2027-01-02T21:15:00Z"):
        c=c or self.confirm();f=dict(f or self.e["fixture"],state="OFF");return self.l.observe_schedule(f,receipt(f,t),c["head"])
    def result(self,f=None):
        return dict(f or self.e["fixture"],state="OFF",periods=[{"number":i,"type":"REG","hg":1,"ag":0 if i==3 else 1} for i in (1,2,3)])
    def fail_reserve(self):
        self.assertRaises((ValueError,KeyError),self.reserve);self.assertEqual(self.l.snapshot()["events"],0)
    def test_persistence(self):
        r=self.reserve();c=self.confirm(r)
        l=Ledger(self.path);self.assertEqual(l.snapshot()["head"],c["head"]);self.assertEqual(l.snapshot()["confirmed"],1)
    def test_reject_production(self):self.e["scope"]="PRODUCTION";self.fail_reserve()
    def test_reject_real_id(self):self.e["fixture"]["id"]=2026020586;self.fail_reserve()
    def test_wrong_path(self):self.assertRaises(ValueError,Ledger,self.path.with_name("production.sqlite"))
    def test_stale_schedule(self):self.e["schedule"]["seen_at"]="2027-01-02T16:39:59Z";self.fail_reserve()
    def test_future_schedule(self):self.e["schedule"]["seen_at"]="2027-01-02T16:56:00Z";self.fail_reserve()
    def test_incomplete_schedule(self):self.e["schedule"]["complete"]=False;self.fail_reserve()
    def test_schedule_hash(self):self.e["schedule"]["sha256"]="0"*64;self.fail_reserve()
    def test_source_hash(self):self.e["source"]["sha256"]="0"*64;self.fail_reserve()
    def test_code_hash(self):self.e["source"]["code_sha256"]="0"*64;self.fail_reserve()
    def test_future_source(self):self.e["source"]["published_at"]="2027-01-02T16:55:01Z";self.fail_reserve()
    def test_stale_source(self):self.e["source"]["published_at"]="2026-12-29T00:00:00Z";self.fail_reserve()
    def test_29_history(self):self.e["windows"]["AAA"].pop();self.fail_reserve()
    def test_latest_missing(self):self.e["source"]["games"].pop();rehash(self.e);self.fail_reserve()
    def test_older_substitution(self):self.e["windows"]["AAA"]=[1]+list(range(3,32));self.fail_reserve()
    def test_recent_off_after_publish(self):
        self.e["schedule"]["games"][-2]["off_observed_at"]="2027-01-02T16:40:00Z";rehash(self.e);self.fail_reserve()
    def test_event_after_publish(self):
        self.e["source"]["games"][-1]["event_observed_at"]="2027-01-02T16:31:00Z";rehash(self.e);self.fail_reserve()
    def test_event_not_verified(self):
        self.e["source"]["games"][-1]["event_verified"]=False;rehash(self.e);self.fail_reserve()
    def test_unknown_prior_live(self):
        self.e["schedule"]["games"][-2]["state"]="LIVE";rehash(self.e);self.fail_reserve()
    def test_leakage(self):
        self.e["source"]["games"][-1]["id"]=self.e["fixture"]["id"];rehash(self.e);self.fail_reserve()
    def test_wrong_prediction(self):self.e["prediction_sha256"]="0"*64;self.fail_reserve()
    def test_earlier_start_before_reserve(self):
        self.e["fixture"]["earliest_start"]="2027-01-02T17:54:59Z";rehash(self.e);self.fail_reserve()
    def test_late_confirm(self):
        r=self.reserve();self.assertRaises(ValueError,self.confirm,r,"2027-01-02T17:00:01Z");self.assertEqual(self.l.snapshot()["pending"],1)
    def test_readback_hash_fail(self):
        r=self.reserve();q=confirm_receipt(r);q["readback_sha256"]="0"*64
        self.assertRaises(ValueError,self.l.confirm,r["id"],q,r["head"]);self.assertEqual(self.l.snapshot()["confirmed"],0)
    def test_stale_cas(self):
        r=self.reserve();self.assertRaises(ValueError,self.l.reserve,envelope(1),WRITE,ZERO);self.assertEqual(self.l.snapshot()["reserved_total"],1)
    def test_duplicate(self):
        r=self.reserve();self.assertRaises(ValueError,self.l.reserve,self.e,WRITE,r["head"])
    def test_out_of_order(self):
        r=self.reserve(envelope(4));self.assertRaises(ValueError,self.l.reserve,self.e,WRITE,r["head"])
    def test_earlier_revised_after_confirm(self):
        c=self.confirm();f=dict(self.e["fixture"],start="2027-01-02T17:59:59Z",earliest_start="2027-01-02T17:59:59Z")
        self.l.observe_schedule(f,receipt(f,"2027-01-02T17:05:00Z"),c["head"]);self.assertEqual(self.l.snapshot()["hold"],1)
    def test_postpone_then_off_same_id(self):
        c=self.confirm();f=dict(self.e["fixture"],state="PPD")
        s=self.l.observe_schedule(f,receipt(f,"2027-01-02T17:05:00Z"),c["head"])
        f=dict(f,state="FUT",start="2027-01-03T18:00:00Z")
        s=self.l.observe_schedule(f,receipt(f,"2027-01-02T18:00:00Z"),s["head"])
        f=dict(f,state="OFF");s=self.l.observe_schedule(f,receipt(f,"2027-01-03T21:15:00Z"),s["head"])
        v=self.result(f);self.l.settle(v,receipt(v,"2027-01-03T21:16:00Z"),s["head"])
        self.assertEqual(self.l.snapshot()["scored"],1);self.assertEqual(self.l.snapshot()["reserved_total"],1)
    def test_cancel_no_replacement(self):
        c=self.confirm();f=dict(self.e["fixture"],state="CANCELLED");r=self.l.observe_schedule(f,receipt(f,"2027-01-02T17:05:00Z"),c["head"])
        self.assertEqual(self.l.snapshot()["hold"],1);self.assertEqual(self.l.snapshot()["reserved_total"],1)
        self.assertRaises(ValueError,self.l.reserve,self.e,WRITE,r["head"])
    def test_no_result_without_off(self):
        c=self.confirm();v=self.result();self.assertRaises(ValueError,self.l.settle,v,receipt(v,"2027-01-02T21:16:00Z"),c["head"])
    def test_invalid_ot(self):
        r=self.off();v=self.result();v["periods"].append({"number":4,"type":"OT","hg":1,"ag":0})
        self.assertRaises(ValueError,self.l.settle,v,receipt(v,"2027-01-02T21:16:00Z"),r["head"])
    def test_valid_regulation_result(self):
        r=self.off();v=self.result();s=self.l.settle(v,receipt(v,"2027-01-02T21:16:00Z"),r["head"])
        self.assertEqual(self.l.snapshot()["scored"],1)
        with contextlib.closing(self.l.connect()) as c:
            p=json.loads(c.execute("select payload from events where kind='RESULT'").fetchone()[0]);self.assertEqual((p["hg"],p["ag"]),(3,2));self.assertEqual(set(p["scores"]),set(MODELS))
    def test_correction_holds_original(self):
        r=self.off();v=self.result();s=self.l.settle(v,receipt(v,"2027-01-02T21:16:00Z"),r["head"])
        v["periods"][0]["hg"]=2
        self.l.correction(v,receipt(v,"2027-01-02T21:30:00Z"),s["head"])
        self.assertEqual(self.l.snapshot()["scored"],0);self.assertEqual(self.l.snapshot()["hold"],1)
    def test_bad_correction_rejected(self):
        r=self.off();v=self.result();s=self.l.settle(v,receipt(v,"2027-01-02T21:16:00Z"),r["head"])
        v["periods"][0]["hg"]=-1
        self.assertRaises(ValueError,self.l.correction,v,receipt(v,"2027-01-02T21:30:00Z"),s["head"])
        self.assertEqual(self.l.snapshot()["scored"],1)
    def test_milestone_report_boundaries(self):
        for n in (99,100,199,200):
            s=milestone_summary({"reserved_total":200,"scored":n,"hold":200-n,"pending":0})
            self.assertEqual(s["interim_descriptive"],n>=100)
            self.assertEqual(s["final_complete"],n==200)
            self.assertEqual(s["final_if_deadline_now"],"FINAL_200" if n==200 else "INCOMPLETE")
    def test_append_only_sql(self):
        self.reserve()
        with contextlib.closing(self.l.connect()) as c:
            self.assertRaises(sqlite3.IntegrityError,c.execute,"UPDATE events SET hash='x'")
            self.assertRaises(sqlite3.IntegrityError,c.execute,"DELETE FROM events")
    def test_tamper_detected(self):
        self.reserve()
        with contextlib.closing(self.l.connect()) as c:
            c.execute("DROP TRIGGER no_update");c.execute("UPDATE events SET hash=?",("a"*64,))
        self.assertRaises(ValueError,self.l.snapshot)
    def test_two_processes_same_head(self):
        ctx=mp.get_context("spawn");queue=ctx.Queue();barrier=ctx.Barrier(2)
        ps=[ctx.Process(target=racer,args=(self.path,i,ZERO,queue,barrier)) for i in (1,2)]
        for p in ps:p.start()
        out=[queue.get(timeout=40) for p in ps]
        for p in ps:p.join(40);self.assertEqual(p.exitcode,0)
        self.assertEqual(sorted(x[0] for x in out),["FAIL","OK"]);self.assertEqual(self.l.snapshot()["reserved_total"],1)
    def test_cap_199_200_201_concurrent(self):
        head=ZERO
        for i in range(199):head=self.reserve(envelope(i),expected=head)["head"]
        self.assertEqual(self.l.snapshot()["reserved_total"],199)
        ctx=mp.get_context("spawn");queue=ctx.Queue();barrier=ctx.Barrier(2)
        ps=[ctx.Process(target=racer,args=(self.path,i,head,queue,barrier)) for i in (199,200)]
        for p in ps:p.start()
        out=[queue.get(timeout=60) for p in ps]
        for p in ps:p.join(60);self.assertEqual(p.exitcode,0)
        self.assertEqual(sorted(x[0] for x in out),["FAIL","OK"])
        s=self.l.snapshot();self.assertEqual(s["reserved_total"],200)
        self.assertRaises(ValueError,self.l.reserve,envelope(201),WRITE,s["head"])
        self.assertEqual(self.l.snapshot()["reserved_total"],200);self.assertTrue(self.l.milestones()["stop_new"]);self.assertEqual(self.l.milestones()["final_if_deadline_now"],"INCOMPLETE")

if __name__=="__main__":unittest.main(verbosity=2)
