import json,tempfile,unittest
from type_encoding import *
class Tests(unittest.TestCase):
    def setUp(self):self.r=json.loads((HERE/'report_TEST_ONLY.json').read_text())
    def test_population(self):
        v=self.r['observed_vocabulary'];self.assertEqual(sum(v['all_season_shot_type_counts'].values()),53346)
        self.assertEqual(v['all_season_shot_type_counts'][''],609);self.assertEqual(v['all_season_reg_shot_type_counts'][''],605)
        self.assertEqual(v['all_season_games_with_type'][''],356)
    def test_all_blank_still_valid_published_score(self):
        v=self.r['observed_vocabulary'];self.assertEqual(v['all_blank_rows_with_published_valid_xg'],609);self.assertEqual(v['all_blank_published_xg_sum'],'69.315476')
    def test_observed_vocabulary(self):
        self.assertEqual(set(self.r['observed_vocabulary']['all_season_shot_type_counts']),set(TYPES)|{''})
    def test_special_types_all_blank_41(self):
        self.assertEqual(self.r['observed_special_type_41_reg'],{'bat':{'<blank>':10},'between-legs':{'<blank>':3},'poke':{'<blank>':8}})
    def test_nine_specific_special_types(self):
        a=self.r['exact_shot_type_cross_tab']['REG_NINE'];self.assertEqual((a['bat']['<blank>'],a['poke']['<blank>'],a['between-legs']['<blank>']),(3,4,1))
        self.assertEqual(sum(sum(v.values()) for v in a.values()),742)
    def test_41_exact_denominator(self):
        a=self.r['exact_shot_type_cross_tab']['REG_41'];self.assertEqual(sum(sum(v.values()) for v in a.values()),3365);self.assertEqual(a['<missing>'],{'<blank>':6});self.assertEqual(a['deflected'],{'<blank>':1,'DEFL':59,'TIP':1})
    def test_no_donor_support(self):
        v=self.r['observed_vocabulary'];self.assertEqual((v['donor_reg_rows_excluding_all_41'],v['donor_distinct_games']),(49204,598));self.assertEqual(len(v['observed_exact_candidate_fields']),74)
        for t in v['support'].values():self.assertEqual(t['after_exact'],{'rows':0,'distinct_games':0});self.assertEqual(t['after_coarse'],{'rows':0,'distinct_games':0})
    def test_no_target_outcome_or_xg_used_in_donor_fields(self):
        f=set(self.r['observed_vocabulary']['observed_exact_candidate_fields'])
        self.assertFalse(f&{'xGoal','goal','event','shotWasOnGoal','shotID','game_id','shooterPlayerId','goalieIdForShot'})
    def test_coarse_key_ignores_outcome_and_xg(self):
        r={'team':'HOME','homeSkatersOnIce':'5','awaySkatersOnIce':'5','lastEventTeam':'AWAY','arenaAdjustedShotDistance':'12.2','shotAngle':'-31','shotOnEmptyNet':'0','offWing':'1','shotType':'WRIST','lastEventCategory':'SHOT','timeSinceLastEvent':'2','distanceFromLastEvent':'15','shotRebound':'0'}
        self.assertEqual(coarse_key(r),coarse_key({**r,'xGoal':'0.99','event':'GOAL','goal':'1'}));self.assertNotEqual(coarse_key(r),coarse_key({**r,'lastEventCategory':'MISS'}))
    def test_nine_route_counts(self):
        self.assertEqual(self.r['nine_route_counts'],{'OUTCOME_LABEL_ONLY_IN_REVIEWED_FIELDS':13,'PREDECESSOR_CATEGORY_CANDIDATE_ONLY':2,'UNSUPPORTED_NHL_TYPE_IN_OBSERVED_MP_VOCABULARY':8,'PREDECESSOR_IDENTITY_UNVERIFIED':8})
    def test_type_candidate_not_mapped_or_scored(self):
        a=[r for g in self.r['nine'] for r in g['rows'] if r['technical_route']=='UNSUPPORTED_NHL_TYPE_IN_OBSERVED_MP_VOCABULARY']
        self.assertEqual(len(a),8);self.assertEqual(sum((D(r['published_xg']) for r in a),D(0)),D('1.06787'))
        for r in a:self.assertIn(r['candidate_field_evidence']['nhl'],SPECIAL);self.assertIsNone(r['candidate_field_evidence']['mp_encoding'])
    def test_predecessor_candidates(self):
        a=[(g['game'],r) for g in self.r['nine'] for r in g['rows'] if r['technical_route']=='PREDECESSOR_CATEGORY_CANDIDATE_ONLY']
        self.assertEqual([(g,r['mp_id'],r['candidate_field_evidence']['published'],r['candidate_field_evidence']['nhl']) for g,r in a],[(2026020445,26,'SHOT','MISS'),(2026020447,294,'MISS','SHOT')])
    def test_no_approval(self):
        self.assertEqual(self.r['v14_replay_count'],41);self.assertEqual(self.r['new_accepted'],0);self.assertFalse(self.r['production_approved']);self.assertEqual(self.r['odds_papi_credits'],0)
        self.assertEqual(self.r['new_primary_shot_data_requests'],0)
        for g in self.r['nine']:
            self.assertIsNone(g['corrected_xg'])
            for r in g['rows']:self.assertIsNone(r['corrected_xg']);self.assertFalse(r['eligible_for_production'])
    def test_prior_pin(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'data.json';p.write_text('{}')
            with self.assertRaisesRegex(ValueError,'PRIOR_PIN'):run(None,None,None,p,p)
if __name__=='__main__':unittest.main(verbosity=2)
