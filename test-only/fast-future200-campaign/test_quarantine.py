import os,copy,tempfile,unittest
from pathlib import Path
import quarantine as q
from campaign import canon
class Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.path=Path(os.environ["QUARANTINE_PLAN"]);cls.p=q.get_plan(cls.path)
 def test_approved(self):
  self.assertEqual(self.p["approval"],q.APPROVAL)
  self.assertEqual(self.p["max_verified"],473);self.assertFalse(self.p["complete_474_permitted"])
 def test_partition(self):
  c=self.p["candidate"];a=c["previous_verified"];b=c["untouched_ids"]
  self.assertEqual(len(set(a+b+[q.HOLD])),474);self.assertEqual(len(b),428)
  self.assertNotIn(q.HOLD,b);self.assertFalse(set(a)&set(b));self.assertEqual([len(x) for x in c["batches"]],[25]*17+[3])
 def bad(self,k,change):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/"plan";x=copy.deepcopy(self.p);change(x);p.write_bytes(canon(x))
   with self.assertRaises(ValueError):q.get_plan(p)
 def test_hold_reinsert(self): self.bad("hold",lambda x:x["batches"][0].__setitem__(0,q.HOLD))
 def test_prior_duplicate(self): self.bad("prior",lambda x:x["batches"][0].__setitem__(0,x["already_verified"][0]))
 def test_production(self): self.bad("prod",lambda x:x.__setitem__("production_approved",True))
 def test_no_approval(self): self.bad("approval",lambda x:x["approval"].__setitem__("approved",False))
 def test_completion(self): self.bad("finish",lambda x:x.__setitem__("complete_474_permitted",True))
 def test_changed_evidence(self): self.bad("hold",lambda x:x["second_hold"].__setitem__("shift_rows",1))
 def test_new_hold(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);ids=self.p["batches"][0];(p/"batch-attempts.json").write_bytes(canon({"scope":"TEST_ONLY","production_approved":False,"batch":1,"planned":ids,"results":[{"id":ids[0],"status":"HOLD"}]}))
   with self.assertRaises(ValueError):q.finalize(1,p,self.path)
   self.assertFalse((p/"batch-verified.json").exists())
 def test_missing_readback(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d);m=q.manifest();m["batches"]=self.p["batches"];e=p/"expanded";e.write_bytes(canon(m))
   with self.assertRaises(FileNotFoundError):q.gate(2,self.path,e,p,p)
if __name__=="__main__":unittest.main(verbosity=2)
