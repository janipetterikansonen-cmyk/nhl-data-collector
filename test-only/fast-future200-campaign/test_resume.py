import os,copy,json,tempfile,unittest
from pathlib import Path
import resume
from campaign import canon,sha
class ResumeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan=resume.get_plan(Path(os.environ["RESUME_PLAN"]))
        cls.records=cls.plan["prior_artifacts"]
    def test_exact(self):
        m,old,b=resume.partition(self.records)
        self.assertEqual(len(old),45);self.assertEqual(b[0],[2026020154]);self.assertEqual(sum(map(len,b)),429)
        self.assertEqual([len(x) for x in b],[1]+[25]*17+[3])
        self.assertFalse(set(old)&{g for x in b for g in x})
    def test_duplicate(self):
        r=copy.deepcopy(self.records);r[1]["records"][0]["id"]=r[0]["records"][0]["id"]
        with self.assertRaises(ValueError):resume.partition(r)
    def test_missing(self):
        r=copy.deepcopy(self.records);r[1]["records"].pop()
        with self.assertRaises(ValueError):resume.partition(r)
    def test_hold_false_claim(self):
        r=copy.deepcopy(self.records);r[1]["records"][-1]["id"]=resume.HOLD
        with self.assertRaises(ValueError):resume.partition(r)
    def test_swap(self):
        r=copy.deepcopy(self.records);r[0]["records"][0],r[0]["records"][1]=r[0]["records"][1],r[0]["records"][0]
        with self.assertRaises(ValueError):resume.partition(r)
    def test_tamper_pin(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"plan";q=copy.deepcopy(self.plan);q["prior_artifacts"][0]["sha256"]="0"*64;p.write_bytes(canon(q))
            with self.assertRaises(ValueError):resume.get_plan(p)
    def test_hold_skip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"plan";q=copy.deepcopy(self.plan);q["batches"][0]=[2026020155];p.write_bytes(canon(q))
            with self.assertRaises(ValueError):resume.get_plan(p)
    def test_no_readback(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);e=p/"expanded";m=resume.manifest();m["batches"]=self.plan["batches"];e.write_bytes(canon(m))
            with self.assertRaises(FileNotFoundError):resume.gate(2,Path(os.environ["RESUME_PLAN"]),e,p,p)
    def test_tampered_expansion(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);e=p/"expanded";m=resume.manifest();m["batches"]=self.plan["batches"];m["batches"][0]=[2026020155];e.write_bytes(canon(m))
            with self.assertRaises(ValueError):resume.gate(1,Path(os.environ["RESUME_PLAN"]),e,p,p)
if __name__=="__main__":unittest.main(verbosity=2)
