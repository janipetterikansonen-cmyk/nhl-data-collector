import os,pathlib,json,tempfile,unittest,shutil
import reg_remaining_controls as e
from unittest.mock import patch
ROOT=pathlib.Path(os.getenv('EXPANSION_ROOT','fast_future200_stage19/local-preflight'))
class Test(unittest.TestCase):
 def test_sample(self):
  self.assertEqual(len(e.SAMPLE),3)
  self.assertEqual(len({e.url(g,s) for g in e.SAMPLE for s in ('home','away')}),6)
  self.assertTrue(all('www.nhl.com/scores/htmlreports/20262027/T' in e.url(g,s) for g in e.SAMPLE for s in ('home','away')))
 def test_prior_pin(self):
  p=json.loads((ROOT/'sample-plan.json').read_bytes());self.assertEqual(p['max_nhl_requests'],6)
  for g,(label,pin) in e.SAMPLE.items():self.assertEqual(e.sha((ROOT/str(g)/'pbp.json').read_bytes()),pin)
 def test_no_alt_os_source(self):
  with tempfile.TemporaryDirectory() as t:
   path=pathlib.Path(t);(path/'route-receipt.json').write_text(json.dumps({'route':'AWS_FROZEN_ONLY','original_gate':'HOLD','production_approved':False}))
   with patch.object(e,'P',lambda _:path/'route-receipt.json'),patch.object(e,'fetch') as f:
    self.assertRaises(ValueError,e.collect,ROOT);f.assert_not_called()
 def test_stop_after_transport(self):
  with tempfile.TemporaryDirectory() as t:
   path=pathlib.Path(t);(path/'route-receipt.json').write_text(json.dumps({'route':'ORIGINAL_SOURCE19_TEST_ONLY','original_gate':'PASS','production_approved':False}))
   for g in e.SAMPLE:shutil.copytree(ROOT/str(g),path/str(g))
   shutil.copy(ROOT/'name-map.json',path/'name-map.json')
   shutil.copy(ROOT/'sample-plan.json',path/'sample-plan.json')
   shutil.copy(ROOT/'reg-remaining-plan.json',path/'reg-remaining-plan.json')
   with patch.object(e,'P',lambda _:path/'route-receipt.json'),patch.dict(os.environ,{'GITHUB_REF':'refs/heads/test-only/xg-replay59-20261225','GITHUB_RUN_ATTEMPT':'1'}),patch.object(e,'fetch') as f,patch.object(e,'verify',return_value=({},b'', ['transport/status/url'])):
    self.assertRaises(ValueError,e.collect,path);self.assertEqual(f.call_count,1)
    r=json.loads((path/'request-summary.json').read_bytes());self.assertEqual(r['requests'],1)
 def test_already_attempted(self):
  with tempfile.TemporaryDirectory() as t:
   path=pathlib.Path(t);(path/'route-receipt.json').write_text(json.dumps({'route':'ORIGINAL_SOURCE19_TEST_ONLY','original_gate':'PASS','production_approved':False}))
   for g in e.SAMPLE:shutil.copytree(ROOT/str(g),path/str(g))
   shutil.copy(ROOT/'name-map.json',path/'name-map.json')
   shutil.copy(ROOT/'sample-plan.json',path/'sample-plan.json')
   shutil.copy(ROOT/'reg-remaining-plan.json',path/'reg-remaining-plan.json')
   (path/str(next(iter(e.SAMPLE)))/'home.raw').write_text('prior')
   with patch.object(e,'P',lambda _:path/'route-receipt.json'),patch.dict(os.environ,{'GITHUB_REF':'refs/heads/test-only/xg-replay59-20261225','GITHUB_RUN_ATTEMPT':'1'}),patch.object(e,'fetch') as f:
    self.assertRaises(ValueError,e.collect,path);f.assert_not_called()
 def test_exact_six_and_no_more(self):
  with tempfile.TemporaryDirectory() as t:
   path=pathlib.Path(t);(path/'route-receipt.json').write_text(json.dumps({'route':'ORIGINAL_SOURCE19_TEST_ONLY','original_gate':'PASS','production_approved':False}))
   for g in e.SAMPLE:shutil.copytree(ROOT/str(g),path/str(g))
   shutil.copy(ROOT/'name-map.json',path/'name-map.json')
   shutil.copy(ROOT/'sample-plan.json',path/'sample-plan.json')
   shutil.copy(ROOT/'reg-remaining-plan.json',path/'reg-remaining-plan.json')
   with patch.object(e,'P',lambda _:path/'route-receipt.json'),patch.dict(os.environ,{'GITHUB_REF':'refs/heads/test-only/xg-replay59-20261225','GITHUB_RUN_ATTEMPT':'1'}),patch.object(e,'fetch') as f,patch.object(e,'verify',return_value=({},b'',[])):
    e.collect(path);self.assertEqual(f.call_count,6)
    self.assertEqual([x.args[2] for x in f.call_args_list],[e.url(g,s) for g in e.SAMPLE for s in ('home','away')])
 def test_stop_after_freshness(self):
  with tempfile.TemporaryDirectory() as t:
   path=pathlib.Path(t);(path/'route-receipt.json').write_text(json.dumps({'route':'ORIGINAL_SOURCE19_TEST_ONLY','original_gate':'PASS','production_approved':False}))
   for g in e.SAMPLE:shutil.copytree(ROOT/str(g),path/str(g))
   shutil.copy(ROOT/'name-map.json',path/'name-map.json')
   shutil.copy(ROOT/'sample-plan.json',path/'sample-plan.json')
   shutil.copy(ROOT/'reg-remaining-plan.json',path/'reg-remaining-plan.json')
   with patch.object(e,'P',lambda _:path/'route-receipt.json'),patch.dict(os.environ,{'GITHUB_REF':'refs/heads/test-only/xg-replay59-20261225','GITHUB_RUN_ATTEMPT':'1'}),patch.object(e,'fetch') as f,patch.object(e,'verify',side_effect=[({},b'',[]),({},b'', ['date/clock'])]):
    self.assertRaises(ValueError,e.collect,path);self.assertEqual(f.call_count,2)
 def test_wrong_game_plan_pin(self):
  with tempfile.TemporaryDirectory() as t:
   p=pathlib.Path(t)/'plan.json';p.write_bytes((ROOT/'reg-remaining-plan.json').read_bytes()+b' ')
   self.assertRaises(ValueError,e.fixed_plan,p)
 def test_tampered_prior_shift(self):
  with tempfile.TemporaryDirectory() as t:
   path=pathlib.Path(t);shutil.copy(ROOT/'reg-remaining-plan.json',path/'reg-remaining-plan.json')
   g=next(iter(e.SAMPLE));shutil.copytree(ROOT/str(g),path/str(g))
   f=path/str(g)/'fast-shift-source.json';f.write_bytes(f.read_bytes()+b' ')
   self.assertRaises(ValueError,e.source_pins,path,g)
if __name__=='__main__':unittest.main(verbosity=2)
