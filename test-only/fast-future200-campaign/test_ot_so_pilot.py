import os,pathlib as pl,shutil,tempfile,unittest,json,socket
from unittest.mock import patch
import ot_so_pilot as m
import ot_so_adapter as a
from ot_so_real_structure import _parse_real_body
P=pl.Path
ROOT=P(os.environ.get('PILOT_ROOT','fast_future200_stage25/local-preflight'))
class Tests(unittest.TestCase):
 def setUp(self):
  self.net=patch.object(socket,'socket',side_effect=AssertionError('network prohibited'));self.net.start();self.addCleanup(self.net.stop)
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
  self.root=P(self.temp.name)/'out';shutil.copytree(ROOT,self.root)
  self.g=m.GAMES[0];self.row,self.p,self.valid=m.out_sources(self.root,self.g)
 def test_pins(self):
  for g in m.GAMES:m.out_sources(self.root,g)
 def test_wrong_game(self):
  with self.assertRaises(ValueError):m.url(2026020111,'home')
 def test_wrong_side(self):
  with self.assertRaises(ValueError):m.url(self.g,'side')
 def test_modified_plan(self):
  f=self.root/'proposed-pilot.json';f.write_bytes(f.read_bytes()+b' ')
  with self.assertRaisesRegex(ValueError,'proposal pin'):m.out_sources(self.root,self.g)
 def test_modified_source(self):
  f=self.root/str(self.g)/'fast-shift-source.json';f.write_bytes(f.read_bytes()+b' ')
  with self.assertRaisesRegex(ValueError,'source pin'):m.out_sources(self.root,self.g)
 def test_marked_fixture_rejected(self):
  b=a.synthetic_fixture(self.p,self.valid,'home')
  with self.assertRaisesRegex(ValueError,'synthetic'): _parse_real_body(b,self.p,'home')
 def test_real_candidate_core_on_synthetic_unit_input_only(self):
  # Unit input, never a transport or source receipt. Explicitly not source evidence.
  for g in m.GAMES:
   row,p,valid=m.out_sources(self.root,g)
   for side in ('home','away'):
    b=a.synthetic_fixture(p,valid,side).replace(a.MARK,b'')
    rows,stat=_parse_real_body(b,p,side)
    self.assertEqual(list(map(a.key,rows)),[a.key(x) for x in valid if x['teamId']==p[side+'Team']['id']])
 def test_alias_not_allowed_core(self):
  b=a.synthetic_fixture(self.p,self.valid,'away').replace(a.MARK,b'').replace(b'GAUDREAU, FREDERICK',b'GAUDREAU, FREDDY')
  with self.assertRaisesRegex(ValueError,'no aliases'):_parse_real_body(b,self.p,'away')
  f=m.heading_observation(b,self.p,self.valid,'away',self.row['targets'])
  self.assertTrue(f['target_observations'][0]['target_jersey_clock_order_exact'])
  self.assertFalse(f['target_observations'][0]['heading_observations'][0]['strict_heading_match'])
 def test_partial_summary_hold(self):
  m.emit(self.root/'request-summary.json',{'requests':0,'attempted':[], 'stopped':None,'production_approved':False,'accepted_new_snapshots':0,'real_locks':0,'odds_papi_credits':0})
  with self.assertRaisesRegex(ValueError,'complete four-source'):m.complete(self.root)
 def test_stop_first_failure_no_retry(self):
  gate={'original_gate':'PASS','route':'ORIGINAL_SOURCE19_TEST_ONLY','production_approved':False}
  orig=m.load
  with patch.object(m,'load',side_effect=lambda p:gate if p.name=='route-receipt.json' else orig(p)),patch.dict(os.environ,{'GITHUB_REF':'refs/heads/test-only/xg-replay59-20261225','GITHUB_RUN_ATTEMPT':'1'}),patch.object(m,'fetch',side_effect=ValueError('mock transport failure')) as f:
   with self.assertRaisesRegex(ValueError,'source HOLD'):m.collect(self.root)
   self.assertEqual(f.call_count,1)
  q=m.load(self.root/'request-summary.json');self.assertEqual(q['requests'],1);self.assertEqual(len((self.root/'request-journal.jsonl').read_text().splitlines()),1)
 def test_repeat_and_wrong_attempt_hold(self):
  gate={'original_gate':'PASS','route':'ORIGINAL_SOURCE19_TEST_ONLY','production_approved':False}
  orig=m.load
  with patch.object(m,'load',side_effect=lambda p:gate if p.name=='route-receipt.json' else orig(p)),patch.object(m,'fetch') as f:
   with patch.dict(os.environ,{'GITHUB_REF':'refs/heads/test-only/xg-replay59-20261225','GITHUB_RUN_ATTEMPT':'2'}):
    with self.assertRaisesRegex(ValueError,'execution guard'):m.collect(self.root)
   (self.root/'request-journal.jsonl').write_text('')
   with patch.dict(os.environ,{'GITHUB_REF':'refs/heads/test-only/xg-replay59-20261225','GITHUB_RUN_ATTEMPT':'1'}):
    with self.assertRaisesRegex(ValueError,'already begun'):m.collect(self.root)
   self.assertEqual(f.call_count,0)
 def test_original_gate_hold(self):
  with patch.object(m,'load',return_value={'original_gate':'HOLD','route':'NONE','production_approved':False}),patch.object(m,'fetch') as f:
   with self.assertRaisesRegex(ValueError,'original source gate'):m.collect(self.root)
   self.assertEqual(f.call_count,0)
if __name__=='__main__':unittest.main(verbosity=2)
