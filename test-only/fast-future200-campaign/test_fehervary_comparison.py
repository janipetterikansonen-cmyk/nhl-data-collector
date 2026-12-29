import os,copy,unittest,zipfile,hashlib
import fehervary_comparison as a
P=a.P
ROOT=P(os.environ.get('STAGE13_RUN','fast_future200_stage13/stage13-run.zip'))
class Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  with a.open_pinned(ROOT) as z:
   g=str(a.GAME);x=f'replay/{g}-archived-json';y=f'replay/{g}-html-derived'
   cls.data=(a.j(z,x+'/fast-raw.json'),a.j(z,y+'/fast-raw.json'),a.j(z,g+'/pbp.json'),a.j(z,g+'/fast-shift-source.json'),a.j(z,g+'/derived-shifts.json'),z.read(g+'/home.raw'))
 def setUp(self):
  self.l,self.r,self.p,self.s,self.d,self.h=copy.deepcopy(self.data)
 def compare(self):return a.targeted_control(self.l,self.r,self.p,self.s,self.d,self.h,a.GAME)
 def invalid(self):self.assertRaises(ValueError,self.compare)
 def target_row(self):return next(r for r in self.r if r['event_type']=='CHANGE' and r['ids_on']=='8480796')
 def test_actual_case(self):
  original=copy.deepcopy((self.l,self.r,self.p,self.s,self.d,self.h))
  v=self.compare();self.assertEqual(v['target_tokens'],42);self.assertEqual(v['target_shifts'],21);self.assertEqual(v['original_raw_gate'],'HOLD');self.assertFalse(v['raw_exact'])
  self.assertEqual(original,(self.l,self.r,self.p,self.s,self.d,self.h))
 def test_wrong_game(self):self.p['id']=2026020093;self.invalid()
 def test_wrong_roster_team(self):next(r for r in self.p['rosterSpots'] if r['playerId']==a.PID)['teamId']=14;self.invalid()
 def test_wrong_jersey(self):next(r for r in self.p['rosterSpots'] if r['playerId']==a.PID)['sweaterNumber']=43;self.invalid()
 def test_wrong_roster_name(self):next(r for r in self.p['rosterSpots'] if r['playerId']==a.PID)['lastName']['default']='Fehervary';self.invalid()
 def test_duplicate_roster(self):self.p['rosterSpots'].append(copy.deepcopy(next(r for r in self.p['rosterSpots'] if r['playerId']==a.PID)));self.invalid()
 def test_wrong_shift_team(self):next(r for r in self.s['data'] if r['playerId']==a.PID)['teamId']=14;self.invalid()
 def test_wrong_shift_game(self):next(r for r in self.s['data'] if r['playerId']==a.PID)['gameId']=2026020093;self.invalid()
 def test_wrong_shift_spelling(self):next(r for r in self.s['data'] if r['playerId']==a.PID)['lastName']='Fehervári';self.invalid()
 def test_duplicate_shift(self):self.s['data'].append(copy.deepcopy(next(r for r in self.s['data'] if r['playerId']==a.PID)));self.invalid()
 def test_shift_duration(self):next(r for r in self.d['data'] if r['playerId']==a.PID)['duration']='00:01';self.invalid()
 def test_missing_html(self):self.h=b'';self.invalid()
 def test_duplicate_html_heading(self):self.h+=b'class="playerHeading + border" colspan="8">42 FEHERVARY, MARTIN</td>';self.invalid()
 def test_wrong_html_jersey(self):self.h=self.h.replace(b'42 FEHERVARY, MARTIN',b'43 FEHERVARY, MARTIN');self.invalid()
 def test_changed_player_id(self):self.target_row()['ids_on']='9999999';self.invalid()
 def test_changed_period_clock(self):self.target_row()['period_seconds']+=1;self.invalid()
 def test_change_description(self):self.target_row()['description']+='!';self.invalid()
 def test_nonchange_xg(self):next(r for r in self.r if isinstance(r['xg'],float))['xg']+=.01;self.invalid()
 def test_missing_raw_row(self):self.r.pop();self.invalid()
 def test_other_bound_nonreversible(self):
  pid=8483515;old='Juraj SlafkovskÃ½';new='Juraj Slafkovsky'
  for x in self.s['data']:
   if x['playerId']==pid:x['lastName']='Slafkovsky'
  for row in self.l:
   if row['event_type']=='CHANGE':
    for k in ('players_on','players_off','description'):row[k]=row[k].replace(old,new)
  self.invalid()
if __name__=='__main__':unittest.main(verbosity=2)
