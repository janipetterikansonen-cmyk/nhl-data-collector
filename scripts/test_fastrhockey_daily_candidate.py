import copy,json,unittest
from pathlib import Path
from build_fastrhockey_daily_candidate import build
class Test(unittest.TestCase):
 def setUp(self):
  self.c=json.loads(Path("data/audit/fastrhockey-cache-seed-20261222.json").read_text())
  self.p=json.loads(Path("data/audit/fastrhockey-live-window-20261222.json").read_text())
  self.n=json.loads(Path("data/audit/fastrhockey-live-new-20261222.json").read_text())
  self.c["games"]=[g for g in self.c["games"] if g["id"] not in self.p["new_ids"]]
 def test_replay(self):
  r=build(self.c,self.p,self.n)
  self.assertEqual(len(r["games"]),533)
  expected=json.loads(Path("data/audit/fastrhockey-live-xg30-20261222.json").read_text())
  self.assertEqual(r["teams"],expected["teams"])
 def test_no_new(self):
  r=build(self.c,self.p,self.n)
  self.p["new_ids"]=[]
  self.assertEqual(build(r,self.p,{"games":[]})["teams"],r["teams"])
 def test_missing_game(self):
  self.n["games"].pop()
  with self.assertRaises(AssertionError): build(self.c,self.p,self.n)
 def test_duplicate(self):
  self.c["games"].append(self.c["games"][0])
  with self.assertRaises(AssertionError): build(self.c,self.p,self.n)
 def test_rejected(self):
  self.n["games"][0]["eligible"]=False
  with self.assertRaises(AssertionError): build(self.c,self.p,self.n)
 def test_missing_team(self):
  self.p["teams"].pop()
  with self.assertRaises(AssertionError): build(self.c,self.p,self.n)
 def test_short_window(self):
  self.p["teams"][0]["ids"].pop()
  with self.assertRaises(AssertionError): build(self.c,self.p,self.n)
 def test_invalid_xg(self):
  i=self.p["teams"][0]["ids"][0]
  g=next(g for g in self.c["games"]+self.n["games"] if g["id"]==i)
  g["teams"][0]["xg"]=float("nan")
  with self.assertRaises(AssertionError): build(self.c,self.p,self.n)
if __name__=="__main__": unittest.main(verbosity=2)
