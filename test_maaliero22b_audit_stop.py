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
    def test_analysis(self):
        m=[[0.0]*41 for _ in range(41)]
        m[1][0]=1.0
        rows=[{"id":i,"lock":{"base":m,"shadow":m},"result":{"home_60":1,"away_60":0}} for i in range(200)]
        with self.assertRaises(ValueError): analyze(rows[:199])
        a=analyze(rows)
        self.assertEqual(a["base"]["logloss"],0)
        self.assertEqual(a["base"]["pair_hits"],{16:100,32:100,64:100})
        self.assertEqual(a["paired_shadow_minus_base"]["mean"],0)
if __name__=="__main__": unittest.main()
