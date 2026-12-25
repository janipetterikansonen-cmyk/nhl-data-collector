import copy,unittest
from remote_cas import *
class Tests(unittest.TestCase):
 def test_seed(self):self.assertEqual(validate(seed()),199)
 def test_200(self):self.assertEqual(validate(append(seed(),MIN_ID+199,"A")),200)
 def test_201(self):self.assertRaises(ValueError,append,append(seed(),MIN_ID+199,"A"),MIN_ID+200,"B")
 def test_real_id(self):self.assertRaises(ValueError,append,seed(),2026020586,"bad")
 def test_duplicate(self):self.assertRaises(ValueError,append,seed(),MIN_ID,"bad")
 def test_prefix(self):
  s=seed();t=append(s,MIN_ID+199,"A");require_append_only(s,t)
  u=copy.deepcopy(t);u["rows"][0]["actor"]="tampered";self.assertRaises(ValueError,require_append_only,s,u)
 def test_scope(self):
  s=seed();s["scope"]="PRODUCTION";self.assertRaises(ValueError,validate,s)
 def test_hash(self):
  s=seed();s["head"]="bad";self.assertRaises(ValueError,validate,s)
 def test_utc(self):self.assertEqual(date_header("Fri, 25 Dec 2026 12:00:00 GMT").isoformat(),"2026-12-25T12:00:00+00:00")
 def test_missing_date(self):self.assertRaises(ValueError,date_header,None)
 def test_exact_boundary(self):self.assertTrue(deadline_ok("2026-12-25T12:00:00Z","2026-12-25T13:00:00Z"))
 def test_late(self):self.assertFalse(deadline_ok("2026-12-25T12:00:01Z","2026-12-25T13:00:00Z"))
if __name__=="__main__":unittest.main(verbosity=2)
