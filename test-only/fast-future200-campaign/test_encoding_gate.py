import os,pathlib,json,copy,unittest
import encoding_gate as e
P=pathlib.Path
ROOT=P(os.getenv('PRIOR_ROOT','fast_future200_stage12/readback'))
G=2026020153
class Test(unittest.TestCase):
 def setUp(self):
  self.a=e.read(ROOT/'replay'/f'{G}-archived-json'/'fast-raw.json');self.b=e.read(ROOT/'replay'/f'{G}-html-derived'/'fast-raw.json')
  self.p=e.read(ROOT/str(G)/'pbp.json');self.s=e.read(ROOT/str(G)/'fast-shift-source.json')
  self.i=next(i for i,(a,b) in enumerate(zip(self.a,self.b)) if a!=b and a['players_on']!=b['players_on'])
 def run_gate(self):return e.encoding_compare(self.a,self.b,self.p,self.s)
 def test_real_candidate(self):self.assertEqual(self.run_gate()['status'],'CONTROL_DISPLAY_ENCODING_EXPLAINED')
 def test_true_raw(self):self.b=copy.deepcopy(self.a);self.assertEqual(self.run_gate()['status'],'CONTROL_RAW_EXACT')
 def test_bad_id(self):
  self.b[self.i]['ids_on']='9999999';self.assertEqual(self.run_gate()['status'],'HOLD')
 def test_wrong_roster_id(self):
  next(x for x in self.p['rosterSpots'] if x['playerId']==8482116)['playerId']=9999999;self.assertEqual(self.run_gate()['status'],'HOLD')
 def test_wrong_source_name(self):
  for x in self.s['data']:
   if x['playerId']==8482116:x['lastName']='Stutzle'
  self.assertEqual(self.run_gate()['status'],'HOLD')
 def test_nondecode(self):
  self.assertIsNone(e.reversible('Martin Fehervary','Martin Fehérváry'))
  self.assertIsNone(e.reversible('Will Borgen','William Borgen'))
 def test_arbitrary_edit(self):
  self.b[self.i]['players_on']='Wrong Name';self.b[self.i]['description']='ON: Wrong Name; OFF: '+self.b[self.i]['players_off'];self.assertEqual(self.run_gate()['status'],'HOLD')
 def test_description_only(self):
  self.b[self.i]['description']+='!';self.assertEqual(self.run_gate()['status'],'HOLD')
 def test_timing(self):
  self.b[self.i]['period_seconds']+=1;self.assertEqual(self.run_gate()['status'],'HOLD')
 def test_line_count(self):
  self.b.pop();self.assertEqual(self.run_gate()['status'],'HOLD')
 def test_duplicate_source_name(self):
  x=next(x for x in self.s['data'] if x['playerId']==8482116 and x['typeCode']==517);x['lastName']='Fake';self.assertEqual(self.run_gate()['status'],'HOLD')
 def test_nonchange_xg(self):
  i=next(i for i,r in enumerate(self.b) if r['event_type']=='SHOT' and isinstance(r['xg'],float));self.b[i]['xg']+=0.01;self.assertEqual(self.run_gate()['status'],'HOLD')
 def test_duplicate_token(self):
  self.a[self.i]['players_on']+=', Tim StÃ¼tzle';self.b[self.i]['players_on']+=', Tim Stützle'
  for r in (self.a[self.i],self.b[self.i]):
   r['ids_on']+=', 8482116';r['description']='ON: '+r['players_on']+'; OFF: '+r['players_off']
  self.assertEqual(self.run_gate()['status'],'HOLD')
 def test_wrong_team(self):
  next(x for x in self.s['data'] if x['playerId']==8482116 and x['typeCode']==517)['teamId']=999;self.assertEqual(self.run_gate()['status'],'HOLD')
if __name__=='__main__':unittest.main(verbosity=2)
