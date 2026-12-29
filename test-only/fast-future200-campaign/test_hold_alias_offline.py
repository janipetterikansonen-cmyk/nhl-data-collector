import os,copy,json,unittest,tempfile,shutil
from pathlib import Path
from unittest.mock import patch
import hold_alias_offline as e
import html_shift_adapter as ha
import name_batch1_compare as bc
import fehervary_comparison as fc
ROOT=Path(os.environ['ALIAS_ROOT'])
class Test(unittest.TestCase):
 def setUp(self):
  self.d,self.p,self.s,self.entries=e.exact_inputs(ROOT)
  self.body=(self.d/'away.raw').read_bytes()
 def test_exact_structure(self):
  r=e.analyse(ROOT,False)
  self.assertEqual(r['all_shift_rows'],746);self.assertEqual(r['original_strict_parser'],'HOLD');self.assertFalse(r['production_approved'])
  self.assertEqual(set(r['headings']),set(e.TARGETS));self.assertEqual(r['nhl_calls'],0)
 def test_original_parser_unchanged(self):
  orig=ha.ALIASES
  e.analyse(ROOT,False)
  self.assertIs(ha.ALIASES,orig)
  with self.assertRaisesRegex(ValueError,'unmapped/ambiguous player'):ha.parse(self.body,self.p,'away',e.G,aliases=False)
 def test_wrong_game(self):
  p=copy.deepcopy(self.p);p['id']+=1
  with self.assertRaises(ValueError):e.exact_headings(self.body,p,'away')
 def test_wrong_side(self):
  with self.assertRaises(ValueError):e.exact_headings(self.body,self.p,'home')
 def test_wrong_team(self):
  p=copy.deepcopy(self.p);p['awayTeam']['id']=21
  with self.assertRaises(ValueError):e.exact_headings(self.body,p,'away')
 def test_wrong_id(self):
  p=copy.deepcopy(self.p);next(x for x in p['rosterSpots'] if x['playerId']==8478136)['playerId']=1
  with self.assertRaises(ValueError):e.exact_headings(self.body,p,'away')
 def test_wrong_localized_name(self):
  p=copy.deepcopy(self.p);next(x for x in p['rosterSpots'] if x['playerId']==8484958)['firstName']['fi']='Other'
  with self.assertRaises(ValueError):e.exact_headings(self.body,p,'away')
 def test_wrong_html(self):
  b=self.body.replace(b'MIDDLETON, JACOB',b'MIDDLETON, JOE',1)
  self.assertNotEqual(b,self.body)
  with self.assertRaises(ValueError):e.exact_headings(b,self.p,'away')
 def test_modified_pinned_source(self):
  with tempfile.TemporaryDirectory() as t:
   path=Path(t)/'fixture';shutil.copytree(ROOT,path)
   f=path/str(e.G)/'fast-shift-source.json';f.write_bytes(f.read_bytes()+b' ')
   with self.assertRaisesRegex(ValueError,'source pin'):e.exact_inputs(path)
 def test_alias_restored_on_parser_error(self):
  orig=ha.ALIASES;real=ha.parse
  def fail(*a,**kw):
   if kw.get('aliases'):raise ValueError('injected HOLD')
   return real(*a,**kw)
  with patch.object(ha,'parse',side_effect=fail):
   with self.assertRaisesRegex(ValueError,'injected HOLD'):e.analyse(ROOT,False)
  self.assertIs(ha.ALIASES,orig)
 def test_synthetic_display_only_not_xg_evidence(self):
  left=e.load(self.d/'fast-raw.json');right=copy.deepcopy(left);derived=e.load(self.d/'derived-shifts.json');r=fc.roster(self.p)
  for row in right:
   if row['event_type']!='CHANGE':continue
   for side in ('on','off'):
    tok=fc.tokens(row,side)
    if tok:row['players_'+side]=', '.join(r[i][2] for i,n in tok)
   row['description']=fc.description(row)
  diag=bc.compare_raw(left,right,self.p,self.s,derived,self.entries)
  self.assertEqual(diag['target_tokens'],{8478136:48,8484958:28})
  right[0]['period']=999
  with self.assertRaises(ValueError):bc.compare_raw(left,right,self.p,self.s,derived,self.entries)
if __name__=='__main__':unittest.main(verbosity=2)
