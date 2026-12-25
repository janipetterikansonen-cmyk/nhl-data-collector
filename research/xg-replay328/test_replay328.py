import copy,json,pathlib,unittest
from replay328 import validate_targets,shard_targets
HERE=pathlib.Path(__file__).parent
class Guards(unittest.TestCase):
 def setUp(self):
  self.t=json.loads((HERE/'targets.json').read_text())
  self.p1=json.loads((HERE.parent/'xg-replay59/targets.json').read_text())
  self.p2=json.loads((HERE.parent/'xg-replay106/targets.json').read_text())
 def test_full_cohort(self):self.assertEqual(len(validate_targets(self.t,self.p1,self.p2)),328)
 def test_shards(self):
  t=validate_targets(self.t,self.p1,self.p2);s0=shard_targets(t,0);s1=shard_targets(t,1)
  self.assertEqual(len(s0),164);self.assertEqual(len(s1),164);self.assertFalse(set(s0)&set(s1));self.assertEqual(set(s0)|set(s1),set(t))
 def test_prior_overlap(self):
  a=copy.deepcopy(self.t);a['targets'][0]=self.p1['targets'][0]
  with self.assertRaises(AssertionError):validate_targets(a,self.p1,self.p2)
 def test_bad_window(self):
  a=copy.deepcopy(self.t);a['current_window_ids'][0]=999
  with self.assertRaises(AssertionError):validate_targets(a,self.p1,self.p2)
 def test_source_change(self):
  a=copy.deepcopy(self.t);a['source_sha256']='0'*64
  with self.assertRaises(AssertionError):validate_targets(a,self.p1,self.p2)
 def test_bad_shard(self):
  with self.assertRaises(AssertionError):shard_targets(validate_targets(self.t,self.p1,self.p2),2)
if __name__=='__main__':unittest.main()
