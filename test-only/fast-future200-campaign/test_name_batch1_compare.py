import os,copy,unittest,collections as C
from pathlib import Path
import name_batch1_compare as c
import fehervary_comparison as fc
root=Path(os.environ['EXPANSION_ROOT'])
class Test(unittest.TestCase):
 def fixture(self,g):
  d=root/str(g);p=c.load(d/'pbp.json');s=c.load(d/'fast-shift-source.json');left=c.load(d/'fast-raw.json')
  entries=[e for e in c.load(root/'name-map.json')['entries'] if e['gameId']==g]
  derived=copy.deepcopy(s);r=fc.roster(p)
  for a in derived['data']:
   if a['typeCode']==517:
    n=r[a['playerId']][2];a['firstName'],a['lastName']=n.split(' ',1)
  right=copy.deepcopy(left)
  for row in right:
   if row['event_type']!='CHANGE':continue
   for side in ('on','off'):
    tok=fc.tokens(row,side)
    if tok:row['players_'+side]=', '.join(r[i][2] for i,n in tok)
   row['description']=fc.description(row)
  return left,right,p,s,derived,entries
 def test_all_pairs_simulated_display_only(self):
  for g in c.SAMPLE:
   f=self.fixture(g);v=c.compare_raw(*f)
   self.assertEqual(v['target_tokens'],{e['playerId']:sum(e['change_refs'].values()) for e in f[-1]})
   self.assertEqual(v['original_raw_gate'],'HOLD')
 def test_non_display_mutation(self):
  f=self.fixture(2026020118);f[1][0]['period']=999
  with self.assertRaises(ValueError):c.compare_raw(*f)
 def test_wrong_shift_clock(self):
  f=self.fixture(2026020122);row=next(x for x in f[4]['data'] if x['playerId']==8482765 and x['typeCode']==517);row['startTime']='00:00' if row['startTime']!='00:00' else '00:01'
  with self.assertRaises(ValueError):c.compare_raw(*f)
 def test_wrong_target_name(self):
  f=self.fixture(2026020150);e=f[-1][0];e['roster_name']='Wrong Target'
  with self.assertRaises(ValueError):c.compare_raw(*f)
 def test_wrong_id(self):
  f=self.fixture(2026020150);e=f[-1][0];e['playerId']=1
  with self.assertRaises(ValueError):c.compare_raw(*f)
 def test_unknown_html_alias(self):
  f=self.fixture(2026020118);p=f[2];e=f[-1][0];side='home' if p['homeTeam']['id']==e['teamId'] else 'away'
  body=f'<table><tr><td>{e["jersey"]} MIDDLETON, OTHER</td></tr></table>'.encode()
  with self.assertRaises(ValueError):c.headings(body,p,side,p['id'],[e])
if __name__=='__main__':unittest.main(verbosity=2)
