import os,pathlib as pl,shutil,tempfile,unittest,copy,json,socket
from unittest.mock import patch
import ot_so_offline_replay as e
import ot_so_adapter as a
from ot_so_exact_heading import _parse_single_heading
from ot_so_real_structure import _parse_real_body
P=pl.Path
ROOT=P(os.environ.get('OT_REPLAY_ROOT','fast_future200_stage26/local-preflight'))
class Tests(unittest.TestCase):
 def setUp(self):
  self.net=patch.object(socket,'socket',side_effect=AssertionError('network prohibited'));self.net.start();self.addCleanup(self.net.stop)
  self.g=2026020094;self.d,self.r,self.p,self.s,self.v,self.entries=e.exact_inputs(ROOT,self.g)
 def mutate(self,name):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);q=P(t.name)/'root';shutil.copytree(ROOT,q);f=q/name;f.write_bytes(f.read_bytes()+b' ');return q
 def test_both_structures_exact(self):
  self.assertEqual(e.analyse(ROOT,False),e.load(ROOT/'offline-structure.json'))
  self.assertEqual([x['all_shift_rows'] for x in e.analyse(ROOT,False)['games']],[798,762])
 def test_original_strict_hold(self):
  with self.assertRaisesRegex(ValueError,'no aliases'):_parse_real_body((self.d/'away.raw').read_bytes(),self.p,'away')
 def test_fixed_heading_only(self):
  x,st=_parse_single_heading((self.d/'away.raw').read_bytes(),self.p,'away');self.assertEqual(st['exact_diagnostic_heading_count'],1);self.assertEqual(len([s for s in x if s['playerId']==8477919]),19)
 def test_wrong_side(self):
  with self.assertRaisesRegex(ValueError,'fixed game/side/HTML'):_parse_single_heading((self.d/'away.raw').read_bytes(),self.p,'home')
 def test_wrong_game(self):
  p=e.load(ROOT/'2026020112/fast-pbp-source.json')
  with self.assertRaisesRegex(ValueError,'fixed game/side/HTML'):_parse_single_heading((self.d/'away.raw').read_bytes(),p,'away')
 def test_wrong_html(self):
  with self.assertRaisesRegex(ValueError,'fixed game/side/HTML'):_parse_single_heading((self.d/'away.raw').read_bytes()+b' ',self.p,'away')
 def test_wrong_roster_name(self):
  p=copy.deepcopy(self.p);r=next(x for x in p['rosterSpots'] if x['playerId']==8477919);r['firstName']['default']='John'
  with self.assertRaisesRegex(ValueError,'exact roster identity'):_parse_single_heading((self.d/'away.raw').read_bytes(),p,'away')
 def test_wrong_roster_id(self):
  p=copy.deepcopy(self.p);r=next(x for x in p['rosterSpots'] if x['playerId']==8477919);r['playerId']=999
  with self.assertRaisesRegex(ValueError,'exact roster identity'):_parse_single_heading((self.d/'away.raw').read_bytes(),p,'away')
 def test_plan_modified(self):
  q=self.mutate('proposed-offline-replay.json')
  with self.assertRaisesRegex(ValueError,'proposal pin'):e.exact_inputs(q,self.g)
 def test_receipt_modified(self):
  q=self.mutate(str(self.g)+'/away.headers')
  with self.assertRaisesRegex(ValueError,'source pin'):e.exact_inputs(q,self.g)
 def test_source_modified(self):
  q=self.mutate(str(self.g)+'/fast-shift-source.json')
  with self.assertRaisesRegex(ValueError,'source pin'):e.exact_inputs(q,self.g)
 def test_derived_modified(self):
  q=self.mutate(str(self.g)+'/derived-shifts.json');f=q/str(self.g)/'derived-shifts.json';z=e.load(f);z['data'][0]['period']=5;f.write_text(json.dumps(z))
  with self.assertRaisesRegex(ValueError,'derived mismatch'):e.derive(q,self.g,False)
 def test_comparator_synthetic_only(self):
  for g in e.GAMES:
   d,r,p,s,v,entries=e.exact_inputs(ROOT,g);left=e.load(d/'fast-raw.json');right=copy.deepcopy(left);derived=e.load(d/'derived-shifts.json');ro=e.fc.roster(p)
   for row in right:
    if row['event_type']!='CHANGE':continue
    for side in ('on','off'):
     tok=e.fc.tokens(row,side)
     if tok:row['players_'+side]=', '.join(ro[i][2] for i,n in tok)
    row['description']=e.fc.description(row)
   diag=e.compare_raw(left,right,p,s,derived,entries);self.assertEqual(diag['target_tokens'],{x['playerId']:sum(x['change_refs'].values()) for x in entries})
   right[0]['period']=5
   with self.assertRaisesRegex(ValueError,'non-display'):e.compare_raw(left,right,p,s,derived,entries)
if __name__=='__main__':unittest.main(verbosity=2)
