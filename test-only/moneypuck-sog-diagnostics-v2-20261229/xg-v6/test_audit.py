import json,unittest
from pathlib import Path
from audit import compare,identity,row_digest,verified_equal
from decimal import Decimal
class Tests(unittest.TestCase):
 def setUp(self):
  self.r=dict(game_id='20001',id='1',period='1',time='12',teamCode='MTL',shooterPlayerId='1',xCord='42',yCord='5',shotID='0',xGoal='.1',event='MISS')
  self.p=json.loads((Path(__file__).parent/'report.json').read_text())
 def item(self,r):
  k,p=identity(r);return {k:(p,r['shotID'],row_digest(r),r['xGoal'],r['event'])}
 def test_same(self):self.assertEqual(compare(self.item(self.r),self.item(self.r),set(),set())[0],{'all_fields_equal':1})
 def test_reassign(self):self.assertEqual(compare(self.item(self.r),self.item({**self.r,'shotID':'99'}),set(),set())[0],{'shot_id_only':1})
 def test_xg(self):self.assertEqual(compare(self.item(self.r),self.item({**self.r,'xGoal':'.2'}),set(),set())[0],{'other_fields_changed':1,'xg_changed':1})
 def test_class(self):self.assertEqual(compare(self.item(self.r),self.item({**self.r,'event':'SHOT'}),set(),set())[0],{'other_fields_changed':1,'event_class_changed':1})
 def test_coordinate(self):self.assertEqual(compare(self.item(self.r),self.item({**self.r,'xCord':'43'}),set(),set())[0],{'physical_identity_conflict':1})
 def test_game_change(self):self.assertEqual(compare(self.item(self.r),self.item({**self.r,'game_id':'20002'}),set(),set())[0],{'old_only':1,'new_only':1})
 def test_ambiguous(self):
  a=self.item(self.r);self.assertEqual(compare(a,a,set(a),set())[0],{})
 def test_missing(self):
  with self.assertRaises(ValueError):identity({**self.r,'xCord':''})
 def test_aggregate_requires_counts(self):
  r=dict(xg_home_60=.1,xg_away_60=.2,regulation_unblocked_attempts=[1,2],full_game_sog=[1,1])
  a=dict(home_xg=Decimal('.1'),away_xg=Decimal('.2'),home_attempts=1,away_attempts=2,home_sog=1,away_sog=1)
  self.assertTrue(verified_equal(r,a));self.assertFalse(verified_equal(r,{**a,'away_sog':2}))
 def test_history(self):
  p=self.p;self.assertEqual((p['backup_snapshots'],p['backup_distinct_source_hashes'],p['backup_total_records']),(31,29,3258));self.assertEqual((p['rejected34_prior_verified'],p['nine_prior_verified'],p['historic_verified_aggregate_matches_current']),(6,4,6))
 def test_season(self):
  p=self.p;self.assertEqual(p['season_comparison'],{'all_fields_equal':51564,'shot_id_only':506,'new_only':515})
  self.assertEqual(p['season_old']['duplicate_global_shot_ids'],506);self.assertEqual(p['season_new']['duplicate_global_shot_ids'],446)
  self.assertEqual(p['season_old']['ambiguous_keys']+p['season_new']['ambiguous_keys'],0)
 def test_hold(self):
  p=self.p;self.assertEqual(len(p['games']),34);self.assertEqual(sum(g['in_nine'] for g in p['games']),9)
  self.assertTrue(all(g['correction_xg'] is None and g['status']=='HOLD' for g in p['games']))
  self.assertFalse(p['exact_target_source_available']);self.assertFalse(p['production_approved']);self.assertEqual((p['accepted'],p['odds_papi_credits']),(0,0))
if __name__=='__main__':unittest.main(verbosity=2)
