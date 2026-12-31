import csv,json,tempfile,unittest
from sensitivity import *
class Tests(unittest.TestCase):
    def setUp(self):self.r=json.loads((HERE/'report_TEST_ONLY.json').read_text())
    def test_exact_decimal_interval(self):self.assertEqual(interval(D('0.23123'),2),['-0.23123','1.76877'])
    def test_zero(self):self.assertEqual(interval(ZERO,0),['0','0'])
    def test_negative_not_valid(self):
        with self.assertRaisesRegex(ValueError,'INVALID_SCENARIO'):interval(D('-0.1'),0)
    def test_difference_interval(self):self.assertEqual(combine(['-0.2','0.8'],['-0.4','1.6'],True),['-1.8','1.2'])
    def test_near_not_promoted_and_no_double_count(self):
        mp={1:dict(period=1,team='A',xg=D('.2')),2:dict(period=1,team='A',xg=D('.3')),3:dict(period=4,team='A',xg=D('.9'))}
        nhl={90:dict(period=1,team='A',event='SHOT'),91:dict(period=1,team='A',event='MISS'),92:dict(period=1,team='A',event='BLOCK')}
        m={'pairs':[dict(mode='EXACT_UNIQUE_PHYSICAL',left=1,right=90),dict(mode='NEAR_UNIQUE_SUGGESTION_ONLY',left=2,right=91)]}
        diag={'published_reg_xg':{'A':'.5'},'exposure':[dict(id=1,team='A',xg='.2'),dict(id=2,team='A',xg='.3')]}
        a=bounds(mp,nhl,m,diag,'A')
        self.assertEqual(a['mp_without_exact_unblocked_match_ids'],[2]);self.assertEqual(a['nhl_without_exact_unblocked_match_ids'],[91])
        self.assertEqual(a['count_alignment_only_conditional_delta_interval'],['-0.3','0.7'])
        self.assertEqual(a['count_alignment_plus_flagged_exact_rescore_conditional_delta_interval'],['-0.5','1.5'])
        self.assertEqual(a['observed_exposure_or_coverage_union_xg'],'0.5')
        self.assertIsNone(a['corrected_xg'])
    def test_block_excluded_even_exact(self):
        mp={1:dict(period=1,team='A',xg=D('.2'))};nhl={90:dict(period=1,team='A',event='BLOCK')}
        a=bounds(mp,nhl,{'pairs':[dict(mode='EXACT_UNIQUE_PHYSICAL',left=1,right=90)]},{'published_reg_xg':{'A':'.2'},'exposure':[]},'A')
        self.assertEqual(a['count_alignment_only_conditional_delta_interval'],['-0.2','-0.2']);self.assertEqual(a['observed_exposure_or_coverage_union_xg'],'0.2')
    def test_cohorts_and_seals(self):
        self.assertEqual(self.r['v14_replay_count'],41);self.assertEqual(len(self.r['items']),41)
        self.assertEqual(Counter(i['cohort'] for i in self.r['items']),{'original_rejected':34,'recent_verified_control':7})
    def test_observed_exposures(self):
        a=self.r['original_34'];self.assertEqual(a['published_reg_xg'],'214.27898');self.assertEqual(a['observed_flagged_rows'],80);self.assertEqual(a['observed_flagged_published_xg'],'8.11563');self.assertEqual(a['exact_exposed_published_xg'],'7.26597')
        self.assertEqual(a['mp_without_exact_unblocked_match_published_xg'],'0.84966')
        self.assertEqual((a['mp_without_exact_unblocked_match'],a['nhl_without_exact_unblocked_match']),(18,20))
        self.assertEqual(D(a['mp_without_exact_unblocked_match_published_xg'])+D(a['exact_exposed_published_xg']),D(a['exposure_or_coverage_union_published_xg']))
    def test_nine_no_count_change_but_uncertainty(self):
        a=[i for i in self.r['items'] if i['diagnostic_route']=='HOLD_STRUCTURAL_LABEL_SHADOW_ONLY']
        self.assertEqual({i['game'] for i in a},NINE)
        self.assertTrue(all(t['count_alignment_only_conditional_delta_interval']==['0','0'] for i in a for t in i['teams']))
        self.assertTrue(all(any(len(t['exact_exposed_mp_ids'])>0 for t in i['teams']) for i in a))
        self.assertEqual(self.r['original_groups']['HOLD_STRUCTURAL_LABEL_SHADOW_ONLY']['exact_exposed_published_xg'],'1.75654')
    def test_official_conflict_not_ground_truth(self):
        a=[i for i in self.r['items'] if i['official_endpoint_conflict']];self.assertEqual(len(a),6)
        self.assertTrue(all(i['scenario_evidence_scope']=='PBP_ONLY_OFFICIAL_CONFLICT' for i in a))
    def test_every_team_partition(self):
        for i in self.r['items']:
            for t in i['teams']:
                self.assertEqual(t['published_mp_attempts'],t['exact_unique_unblocked_pairs']+len(t['mp_without_exact_unblocked_match_ids']))
                self.assertEqual(t['official_pbp_unblocked_attempts'],t['exact_unique_unblocked_pairs']+len(t['nhl_without_exact_unblocked_match_ids']))
                a,b=map(D,t['count_alignment_only_conditional_delta_interval']);c,d=map(D,t['count_alignment_plus_flagged_exact_rescore_conditional_delta_interval'])
                self.assertLessEqual(c,a);self.assertLessEqual(a,b);self.assertLessEqual(b,d)
    def test_no_production_or_imputation(self):
        self.assertEqual(self.r['new_accepted'],0);self.assertFalse(self.r['production_approved']);self.assertEqual(self.r['odds_papi_credits'],0)
        for i in self.r['items']:
            self.assertIsNone(i['corrected_xg']);self.assertFalse(i['eligible_for_production']);self.assertFalse(i['auto_accept'])
    def test_csv_rows(self):
        with (HERE/'team_sensitivity_TEST_ONLY.csv').open() as f:rows=list(csv.DictReader(f))
        self.assertEqual(len(rows),82);self.assertEqual(len({(r['game'],r['team']) for r in rows}),82)
        self.assertEqual(sum(r['cohort']=='original_rejected' for r in rows),68)
    def test_tampered_sidecar(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'side.json';p.write_text('{}')
            with self.assertRaisesRegex(ValueError,'V14_PIN'):run(None,None,None,p)
if __name__=='__main__':unittest.main(verbosity=2)
