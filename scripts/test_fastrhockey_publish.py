import unittest,tempfile,json,hashlib
from pathlib import Path
from publish_fastrhockey_research_candidate import publish
class Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.src=Path(self.tmp.name)/"candidate";self.dst=Path(self.tmp.name)/"accepted"
  self.p={"production_approved":False,"as_of":"2026-12-22T12:00:00+00:00","teams":list(range(32)),"games":[{"id":1,"teams":[]}]}
 def receipt(self):
  raw=json.dumps(self.p).encode();self.src.write_bytes(raw)
  return {"sha256":hashlib.sha256(raw).hexdigest(),"games":len(self.p["games"])}
 def test_first(self):
  publish(self.src,self.receipt(),self.dst);self.assertEqual(self.src.read_bytes(),self.dst.read_bytes())
 def test_append(self):
  self.test_first();self.p["games"].append({"id":2});publish(self.src,self.receipt(),self.dst);self.assertEqual(self.src.read_bytes(),self.dst.read_bytes())
 def reject(self,receipt):
  old=self.dst.read_bytes()
  with self.assertRaises(AssertionError): publish(self.src,receipt,self.dst)
  self.assertEqual(old,self.dst.read_bytes())
 def test_hash(self):
  self.test_first();r=self.receipt();r["sha256"]="0"*64;self.reject(r)
 def test_older(self):
  self.test_first();self.p["as_of"]="2026-12-21T12:00:00+00:00";self.reject(self.receipt())
 def test_mutation(self):
  self.test_first();self.p["games"][0]["teams"]=[1];self.reject(self.receipt())
 def test_removal(self):
  self.test_first();self.p["games"]=[];self.reject(self.receipt())
 def test_production(self):
  self.test_first();self.p["production_approved"]=True;self.reject(self.receipt())
if __name__=="__main__":unittest.main(verbosity=2)
