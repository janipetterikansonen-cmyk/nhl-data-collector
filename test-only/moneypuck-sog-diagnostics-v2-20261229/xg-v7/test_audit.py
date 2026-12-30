import json,unittest
from pathlib import Path
from audit import valid,changed_counts,verify_original
class Tests(unittest.TestCase):
 def setUp(self):
  self.p=json.loads((Path(__file__).parent/'report.json').read_text())
  self.s=json.loads((Path(__file__).parent/'official-projection.json').read_text())
  self.row=self.s[0]['rows'][0]
 def test_valid(self):self.assertEqual(valid(self.row),self.row)
 def test_id(self):
  with self.assertRaises(ValueError):valid({**self.row,'payload_game':0})
 def test_state(self):
  with self.assertRaises(ValueError):valid({**self.row,'payload_state':'LIVE'})
 def test_shootout_scope(self):
  with self.assertRaises(ValueError):valid({**self.row,'period_type':'INVALID'})
 def test_bad_count(self):
  for count in (-1,3.5,None,True):
   with self.subTest(count=count),self.assertRaises(ValueError):valid({**self.row,'sog':[count,2]})
 def test_change(self):self.assertTrue(changed_counts([self.row,{**self.row,'sog':[1,1]}]))
 def test_same(self):self.assertFalse(changed_counts([self.row,self.row]))
 def test_sha_bound(self):self.assertEqual(len(self.s),18);self.assertTrue(all(x['expected']==x['actual'] for x in self.s))
 def test_history(self):
  p=self.p;self.assertEqual((p['official_game_observations'],p['games_count'],p['official_sog_changes'],p['formerly_verified_to_rejected_evidenced'],p['initial_missing_with_official_change'],p['no_observed_official_change']),(427,34,8,6,2,26))
 def test_nine(self):
  p=self.p;self.assertEqual(p['nine_sog_change'],5);self.assertEqual(sum(g['in_nine'] and g['former_gate_transition_evidenced'] for g in p['games']),4)
 def test_det_three_versions(self):
  g=next(g for g in self.p['games'] if g['game']==2026020450)
  self.assertEqual([(t['before_sog'],t['after_sog']) for t in g['observed_transitions']],[([31,25],[32,25]),([32,25],[32,26])])
 def test_landing_drift(self):
  g=[r for r in self.p['games'] if r['morning_differs_from_target']]
  self.assertEqual([x['game'] for x in g],[2026020531,2026020542,2026020554])
 def test_hold(self):
  p=self.p;self.assertTrue(all(g['status']=='HOLD' and g['corrected_xg'] is None for g in p['games']))
  self.assertEqual(p['regulation_score_unchanged'],34);self.assertFalse(p['production_approved']);self.assertEqual((p['new_accepted'],p['odds_papi_credits']),(0,0))
if __name__=='__main__':unittest.main(verbosity=2)
