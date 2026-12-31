import json,tempfile,unittest
from context_audit import *
class Tests(unittest.TestCase):
    def setUp(self):
        self.r=json.loads((HERE/'report_TEST_ONLY.json').read_text())
        self.row=dict(period='1',time='100',timeSinceLastEvent='5',lastEventxCord='12',lastEventyCord='-3',lastEventTeam='HOME',lastEventCategory='SHOT')
        self.key=context_key(1,95,'HOME',12,-3)
    def test_exact_agrees(self):
        a=find_previous(self.row,2,{self.key:[(0,1,'shot-on-goal')]},{2:1})
        self.assertEqual(a['context_state'],AGREE)
    def test_exact_class_not_used_in_match(self):
        a=find_previous(self.row,2,{self.key:[(0,1,'missed-shot')]},{2:1})
        self.assertEqual(a['context_state'],DIFF);self.assertEqual(a['official_previous_class'],'MISS')
    def test_ambiguous_never_selected_by_class(self):
        a=find_previous(self.row,3,{self.key:[(0,1,'shot-on-goal'),(1,2,'missed-shot')]},{3:2})
        self.assertEqual(a['context_state'],AMBIG);self.assertIsNone(a['official_previous_class'])
    def test_nonadjacent_not_confirmed(self):
        a=find_previous(self.row,3,{self.key:[(0,1,'missed-shot')]},{3:2})
        self.assertEqual(a['context_state'],NONADJ)
    def test_future_excluded(self):
        a=find_previous(self.row,2,{self.key:[(2,1,'shot-on-goal')]},{2:1})
        self.assertEqual(a['context_state'],MISSING)
    def test_period_limit(self):
        self.assertEqual(find_previous({**self.row,'period':'2','time':'1201','timeSinceLastEvent':'5'},2,{}, {2:1})['context_state'],UNSUPPORTED)
    def test_unknown_type(self):
        self.assertEqual(find_previous(self.row,2,{self.key:[(0,1,'unknown')]},{2:1})['context_state'],UNKNOWN)
    def test_missing_fields_never_guessed(self):
        p={'payload':{'homeTeam':{'id':1},'awayTeam':{'id':2}}}
        prev=dict(eventId=1,typeDescKey='delayed-penalty',periodDescriptor=dict(number=1,periodType='REG'),timeInPeriod='01:35',details={'eventOwnerTeamId':1})
        e=adjacent_evidence(self.row,2,p,{2:1},[prev,{}])
        self.assertEqual(e['comparison_state'],'IMMEDIATE_EVENT_MISSING_PHYSICAL_FIELDS');self.assertEqual(e['immediate_event']['coordinates'],[None,None])
    def test_coordinate_difference_no_inference(self):
        p={'payload':{'homeTeam':{'id':1},'awayTeam':{'id':2}}}
        prev=dict(eventId=1,typeDescKey='hit',periodDescriptor=dict(number=1,periodType='REG'),timeInPeriod='01:35',details={'eventOwnerTeamId':1,'xCoord':10,'yCoord':-2})
        e=adjacent_evidence(self.row,2,p,{2:1},[prev,{}])
        self.assertEqual(e['comparison_state'],'PHYSICAL_FIELDS_DIFFER');self.assertEqual(e['different_fields'],['x','y'])
    def test_nine_full_coverage(self):
        a=self.r['nine'];self.assertEqual((a['games'],a['exact_regulation_rows'],a['unmatched_or_nonexact_regulation_rows']),(9,742,0))
        self.assertEqual(a['context_states'],{AGREE:732,DIFF:2,MISSING:8})
    def test_nine_type_and_predecessor_evidence(self):
        a=self.r['nine'];self.assertEqual(a['shot_type_states'],{'AGREE':734,'MP_TYPE_BLANK':8})
        self.assertEqual(a['context_or_type_difference'],{'rows':10,'published_xg':'1.1663'})
        self.assertEqual(a['outcome_difference_with_context_verified_and_type_agree'],{'rows':13,'published_xg':'0.59024'})
        self.assertEqual(a['additional_exact_adjacent_predecessor_difference'],{'rows':0,'published_xg':'0'})
    def test_expanded_uncertainty_not_verified_error(self):
        a=self.r['nine'];self.assertEqual(a['unresolved_context_not_already_flagged'],{'rows':8,'published_xg':'0.45523'})
        self.assertEqual(a['unresolved_context_immediate_comparison'],{'IMMEDIATE_EVENT_MISSING_PHYSICAL_FIELDS':5,'PHYSICAL_FIELDS_DIFFER':3})
        self.assertEqual(a['union_exact_rows'],{'rows':23,'published_xg':'1.75654'})
    def test_controls_show_unresolved_context_too(self):
        a=self.r['control_7'];self.assertEqual(a['unresolved_predecessor_context'],{'rows':7,'published_xg':'0.44973'})
        self.assertEqual(a['exact_adjacent_predecessor_class_difference']['rows'],0)
    def test_population_and_no_imputation(self):
        self.assertEqual(self.r['v14_replay_count'],41);self.assertEqual(len(self.r['items']),41)
        self.assertEqual(self.r['original_34']['exact_regulation_rows'],2798)
        self.assertFalse(self.r['production_approved']);self.assertEqual(self.r['new_accepted'],0);self.assertEqual(self.r['odds_papi_credits'],0)
        for g in self.r['items']:
            self.assertIsNone(g['corrected_xg']);self.assertFalse(g['eligible_for_production'])
            for row in g['flagged_or_context_hypothesis_rows']:self.assertIsNone(row['corrected_xg'])
    def test_source_pin(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'side.json';p.write_text('{}')
            with self.assertRaisesRegex(ValueError,'V14_PIN'):run(None,None,None,p)
if __name__=='__main__':unittest.main(verbosity=2)
