import os,copy,unittest,tempfile,shutil
from pathlib import Path
from unittest.mock import patch
import reg_alias_offline as e
import html_shift_adapter as ha
import reg_remaining_compare as bc
import fehervary_comparison as fc
ROOT=Path(os.environ['ALIAS_ROOT'])
class Test(unittest.TestCase):
 def setUp(self):
  self.g=2026020132;self.d,self.p,self.s,self.entries,self.targets=e.exact_inputs(ROOT,self.g)
  self.body=(self.d/'away.raw').read_bytes()
 def test_all_structures(self):
  r=e.analyse(ROOT,False)
  self.assertEqual([x['all_shift_rows'] for x in r['games']],[729,718])
  self.assertEqual(sum(len(x['headings']) for x in r['games']),2)
  self.assertFalse(r['production_approved']);self.assertEqual(r['nhl_calls'],0)
 def test_original_parser_unchanged(self):
  orig=ha.ALIASES;e.analyse(ROOT,False);self.assertIs(ha.ALIASES,orig)
  for side in ('away',):
   with self.assertRaisesRegex(ValueError,'unmapped/ambiguous player'):ha.parse((self.d/(side+'.raw')).read_bytes(),self.p,side,self.g,aliases=False)
 def test_wrong_game(self):
  p=copy.deepcopy(self.p);p['id']+=1
  with self.assertRaises(ValueError):e.exact_headings(self.body,p,'away',self.g,self.targets)
 def test_wrong_side(self):
  with self.assertRaises(ValueError):e.exact_headings(self.body,self.p,'home',self.g,self.targets)
 def test_wrong_team(self):
  p=copy.deepcopy(self.p);p['awayTeam']['id']=21
  with self.assertRaises(ValueError):e.exact_headings(self.body,p,'away',self.g,self.targets)
 def test_wrong_id(self):
  p=copy.deepcopy(self.p);next(x for x in p['rosterSpots'] if x['playerId']==8478840)['playerId']=1
  with self.assertRaises(ValueError):e.exact_headings(self.body,p,'away',self.g,self.targets)
 def test_wrong_localized_name(self):
  p=copy.deepcopy(self.p);next(x for x in p['rosterSpots'] if x['playerId']==8478840)['firstName']['fi']='Other'
  with self.assertRaises(ValueError):e.exact_headings(self.body,p,'away',self.g,self.targets)
 def test_wrong_html(self):
  b=self.body.replace(b'BORGEN, WILLIAM',b'BORGEN, BILL',1);self.assertNotEqual(b,self.body)
  with self.assertRaises(ValueError):e.exact_headings(b,self.p,'away',self.g,self.targets)
 def test_modified_pinned_source(self):
  with tempfile.TemporaryDirectory() as t:
   path=Path(t)/'fixture';shutil.copytree(ROOT,path)
   f=path/str(self.g)/'fast-shift-source.json';f.write_bytes(f.read_bytes()+b' ')
   with self.assertRaisesRegex(ValueError,'source pin'):e.exact_inputs(path,self.g)
 def test_modified_plan(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'plan.json';p.write_bytes((ROOT/'reg-alias-plan.json').read_bytes()+b' ')
   with self.assertRaisesRegex(ValueError,'plan SHA'):e.plan(p)
 def test_alias_restored_on_parser_error(self):
  orig=ha.ALIASES;real=ha.parse
  def fail(*a,**kw):
   if kw.get('aliases'):raise ValueError('injected HOLD')
   return real(*a,**kw)
  with patch.object(ha,'parse',side_effect=fail):
   with self.assertRaisesRegex(ValueError,'injected HOLD'):e.analyse_game(ROOT,self.g,False)
  self.assertIs(ha.ALIASES,orig)
 def test_other_game_exact_home_only(self):
  g=2026020136;d,p,s,entries,targets=e.exact_inputs(ROOT,g)
  body=(d/'home.raw').read_bytes()
  with self.assertRaisesRegex(ValueError,'unmapped/ambiguous player'):ha.parse(body,p,'home',g,aliases=False)
  proof,allowed=e.exact_headings(body,p,'home',g,targets)
  self.assertEqual(set(proof),{8478136});self.assertEqual(len(allowed),1)
  with self.assertRaises(ValueError):e.exact_headings(self.body,p,'home',g,targets)
 def test_tampered_header(self):
  with tempfile.TemporaryDirectory() as t:
   path=Path(t)/'fixture';shutil.copytree(ROOT,path)
   f=path/str(self.g)/'away.headers';f.write_bytes(f.read_bytes()+b' ')
   with self.assertRaisesRegex(ValueError,'source pin'):e.exact_inputs(path,self.g)
 def test_all_raw_synthetic_display_only_not_xg_evidence(self):
  for g in e.SAMPLE:
   d,p,s,entries,targets=e.exact_inputs(ROOT,g);left=e.load(d/'fast-raw.json');right=copy.deepcopy(left);derived=e.load(d/'derived-shifts.json');r=fc.roster(p)
   for row in right:
    if row['event_type']!='CHANGE':continue
    for side in ('on','off'):
     tok=fc.tokens(row,side)
     if tok:row['players_'+side]=', '.join(r[i][2] for i,n in tok)
    row['description']=fc.description(row)
   diag=bc.compare_raw(left,right,p,s,derived,entries)
   self.assertEqual(diag['target_tokens'],{x['playerId']:sum(x['change_refs'].values()) for x in entries})
   right[0]['period']=999
   with self.assertRaises(ValueError):bc.compare_raw(left,right,p,s,derived,entries)
if __name__=='__main__':unittest.main(verbosity=2)
