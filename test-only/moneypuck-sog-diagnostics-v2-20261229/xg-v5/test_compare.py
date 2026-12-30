import json,pathlib,unittest
from copy import deepcopy
from compare import compare_rows,compare_event_keys
class Tests(unittest.TestCase):
    def setUp(self):
        self.row=dict(shotID='0',id='20',game_id='2026020619',period='1',time='15',teamCode='MTL',shooterPlayerId='12',xCord='20',yCord='5',xGoal='.1',event='MISS')
        self.report=json.loads((pathlib.Path(__file__).parent/'report.json').read_text())
    def test_same(self):self.assertTrue(compare_rows([self.row],[self.row])['same_rows_by_id'])
    def test_reassign(self):
        r=compare_rows([self.row],[{**self.row,'shotID':'51564'}])
        self.assertFalse(r['same_rows_by_id']);self.assertTrue(r['stable_excluding_shot_id']);self.assertEqual(r['shot_id_reassigned'],['20'])
    def test_xg(self):
        r=compare_rows([self.row],[{**self.row,'xGoal':'.2'}]);self.assertFalse(r['stable_excluding_shot_id']);self.assertEqual(r['other_changed_fields'],{'xGoal':1})
    def test_class(self):self.assertFalse(compare_rows([self.row],[{**self.row,'event':'SHOT'}])['stable_excluding_shot_id'])
    def test_identity_change(self):
        for f in ('game_id','period','time','teamCode','shooterPlayerId','xCord','yCord'):
            with self.subTest(field=f):self.assertEqual(compare_event_keys([self.row],[{**self.row,f:'999'}])['physical_identity_changed'],['20'])
    def test_missing(self):self.assertFalse(compare_rows([self.row],[])['stable_excluding_shot_id'])
    def test_added(self):self.assertFalse(compare_rows([],[self.row])['stable_excluding_shot_id'])
    def test_duplicate_shot(self):
        with self.assertRaises(ValueError):compare_rows([self.row,self.row],[])
    def test_duplicate_event(self):
        with self.assertRaises(ValueError):compare_rows([self.row,{**self.row,'shotID':'1'}],[])
    def test_missing_key(self):
        r={**self.row};del r['xCord']
        with self.assertRaises(ValueError):compare_event_keys([r],[r])
    def test_no_mutation(self):
        a=[self.row];b=[{**self.row,'shotID':'1'}];original=deepcopy((a,b));compare_rows(a,b);self.assertEqual((a,b),original)
    def test_cohort(self):
        r=self.report;self.assertEqual((r['cohort_41_same_rows'],r['cohort_41_rows'],r['nine_same_diagnostics']),(41,3453,9))
        self.assertEqual((r['nine_same_nhl_pbp'],r['nine_same_nhl_landing']),(9,9))
    def test_regression(self):
        r=self.report;self.assertEqual((r['all195_same_rows'],r['all195_same_excluding_shot_id'],r['all195_same_baseline']),(188,194,194))
        self.assertEqual((r['shot_id_reassigned_rows'],r['actual_verified_comparable'],r['actual_verified_xg_exact']),(506,161,161))
    def test_hold(self):
        r=self.report;self.assertEqual((r['nine_verified_corrections'],r['new_accepted'],r['odds_papi_credits']),(0,0,0))
        self.assertFalse(r['production_approved']);self.assertTrue(all(g.get('verified_replacement_xg') is None for g in r['games']))
if __name__=='__main__':unittest.main(verbosity=2)
