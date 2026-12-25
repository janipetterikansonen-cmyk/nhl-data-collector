import copy,json,pathlib,unittest
from replay106 import validate_targets,verify_source
HERE=pathlib.Path(__file__).parent
class Guards(unittest.TestCase):
 def setUp(self):
  self.t=json.loads((HERE/'targets.json').read_text())
  self.p=json.loads((HERE.parent/'xg-replay59/targets.json').read_text())
 def test_targets(self):self.assertEqual(len(validate_targets(self.t,self.p)),106)
 def test_duplicate_target(self):
  a=copy.deepcopy(self.t);a['targets'][0]=a['targets'][1]
  with self.assertRaises(AssertionError):validate_targets(a,self.p)
 def test_prior_overlap(self):
  a=copy.deepcopy(self.t);a['targets'][0]=self.p['targets'][0]
  with self.assertRaises(AssertionError):validate_targets(a,self.p)
 def test_source_change(self):
  a=copy.deepcopy(self.t);a['source_sha256']='0'*64
  with self.assertRaises(AssertionError):validate_targets(a,self.p)
 def test_bad_bytes(self):
  with self.assertRaises(AssertionError):verify_source(b'not the source',{'sha256':'0'*64,'bytes':14,'source_url':self.t['source_url']})
if __name__=='__main__':unittest.main()
