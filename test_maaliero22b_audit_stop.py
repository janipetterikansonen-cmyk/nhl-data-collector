import unittest, tempfile, json
from pathlib import Path
from nhl_maaliero22b_audit import audit,canonical,digest,envelope
from nhl_maaliero22b_stop import reached
from nhl_maaliero22b_analysis import analyze
class Tests(unittest.TestCase):
    def test_threshold(self):
        for n in (199,200,201):
            self.assertEqual(reached(range(n)),n>=200)
        self.assertFalse(reached([1]*200))
    def test_hash(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"x.json"
            r={"a":1}
            p.write_bytes(canonical({"record":r,"sha256":digest(r)}))
            self.assertEqual(envelope(p)["record"],r)
            p.write_bytes(canonical({"record":{"a":2},"sha256":digest(r)}))
            with self.assertRaises(ValueError): envelope(p)
    def test_late_lock(self):
        import hashlib
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); gid=2026020496
            for k in ("locks","results","receipts"): (root/k).mkdir()
            def put(k,r):
                p=root/k/f"{gid}.json"
                p.write_bytes(canonical({"record":r,"sha256":digest(r)}))
                return p
            r={"nhl_game_id":gid,"locked_utc":"2026-12-10T00:01:00Z","official_start_utc":"2026-12-10T00:00:00Z"}
            p=put("locks",r)
            payload={"id":gid,"gameType":2,"gameState":"OFF","startTimeUTC":r["official_start_utc"]}
            put("results",{"nhl_game_id":gid,"lock_sha256":digest(r),"official_payload":payload,"source_sha256":digest(payload)})
            (root/"receipts"/p.name).write_text(json.dumps({"nhl_game_id":gid,"file_sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"server_observed_utc":"2026-12-10T00:02:00Z"}))
            rows,errors=audit(root)
            self.assertEqual(rows,[])
            self.assertEqual(errors[0]["error"],"late lock")
    def test_history_evidence(self):
        import gzip
        from nhl_maaliero22b_history_evidence import preserve
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); source=root/"source.csv"
            source.write_bytes(b"team,xG\nABC,2.5\n")
            p=preserve(source,root/"evidence")
            self.assertEqual(gzip.decompress(p.read_bytes()),source.read_bytes())
            self.assertEqual(preserve(source,root/"evidence"),p)
            p.write_bytes(gzip.compress(b"changed"))
            with self.assertRaises(ValueError): preserve(source,root/"evidence")
    def test_xg_recalculation(self):
        import hashlib
        from nhl_maaliero22b_xg_audit import verify
        lines=["team,gameId,situation,playoffGame,gameDate,xGoalsFor,xGoalsAgainst"]
        ids=[str(2026020000+i) for i in range(1,31)]
        for t in ("ABC","DEF"):
            for i,g in enumerate(ids): lines.append(f"{t},{g},all,0,202611{i+1:02d},3,2")
        raw=("\n".join(lines)+"\n").encode()
        r={"home":"ABC","away":"DEF","home_history":ids,"away_history":ids,"history_sha256":hashlib.sha256(raw).hexdigest(),"history_fetched_utc":"2026-12-01T10:00:00Z","locked_utc":"2026-12-01T11:00:00Z","official_start_utc":"2026-12-02T00:00:00Z","history_cutoff_exclusive":"2026-12-01","lambda_home":2.5*1.00869,"lambda_away":2.5*.88508978}
        verify(r,raw)
        r["lambda_home"]+=.1
        with self.assertRaisesRegex(ValueError,"lambda mismatch"): verify(r,raw)
    def test_approval_persistence(self):
        from nhl_maaliero22b_approve import persist
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            a={"1":{"lock_sha256":"a","result_sha256":"b","raw_inputs_verified":True}}
            self.assertEqual(persist(root,a),1)
            p=root/"audit"/"independent_approvals.json"
            original=p.read_bytes()
            self.assertEqual(persist(root,a),0)
            self.assertEqual(p.read_bytes(),original)
            with self.assertRaisesRegex(ValueError,"Existing approval differs"):
                persist(root,{"1":{**a["1"],"lock_sha256":"changed"}})
            self.assertEqual(p.read_bytes(),original)
            self.assertEqual(persist(root,{"2":a["1"]}),1)
            self.assertEqual(set(json.loads(p.read_text())),{"1","2"})
    def test_finalize(self):
        from unittest.mock import patch
        from nhl_maaliero22b_finalize import finalize
        rows=[{"id":i,"lock_sha256":str(i),"result_sha256":str(i)} for i in range(201)]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with patch("nhl_maaliero22b_finalize.approved",return_value=(rows[:199],[])):
                self.assertFalse(finalize(root))
            with patch("nhl_maaliero22b_finalize.approved",return_value=(rows,[])), patch("nhl_maaliero22b_finalize.analyze",return_value={"test":1}) as calc:
                self.assertTrue(finalize(root))
                self.assertEqual(len(calc.call_args.args[0]),200)
                p=root/"audit"/"final_200.json"
                self.assertEqual([x["id"] for x in json.loads(p.read_text())["cohort"]],list(range(200)))
                original=p.read_bytes()
                self.assertTrue(finalize(root))
                self.assertEqual(p.read_bytes(),original)
                calc.return_value={"test":2}
                with self.assertRaisesRegex(ValueError,"Final report differs"): finalize(root)
                self.assertEqual(p.read_bytes(),original)
    def test_evidence_budget(self):
        from nhl_maaliero22b_history_evidence import check_budget
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"a.csv.gz").write_bytes(b"a"*10)
            (root/"b.csv.gz").write_bytes(b"b"*10)
            self.assertEqual(check_budget(root,10,20),20)
            with self.assertRaisesRegex(ValueError,"file limit"): check_budget(root,9,20)
            with self.assertRaisesRegex(ValueError,"storage budget"): check_budget(root,10,19)
            self.assertEqual(len(list(root.glob("*.csv.gz"))),2)
    def test_analysis(self):
        m=[[0.0]*41 for _ in range(41)]
        m[1][0]=1.0
        rows=[{"id":i,"lock":{"base":m,"shadow":m},"result":{"home_60":1,"away_60":0}} for i in range(200)]
        with self.assertRaises(ValueError): analyze(rows[:199])
        a=analyze(rows)
        self.assertEqual(a["base"]["logloss"],0)
        self.assertEqual(a["base"]["pair_hits"],{16:100,32:100,64:100})
        self.assertEqual(a["paired_shadow_minus_base"]["mean"],0)
# Include the real-analysis replay regression in the scheduled audit suite.
from test_maaliero22b_final_replay import FinalReplay
if __name__=="__main__": unittest.main()
