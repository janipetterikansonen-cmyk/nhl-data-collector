import copy,json,unittest
from feature_audit import *
def example():
    a=dict(id='25',period='1',time='189',event='SHOT',teamCode='MTL',xCord='-77',yCord='18')
    b=dict(id='26',period='1',time='225',event='SHOT',teamCode='MTL',xGoal='.07167',lastEventCategory='SHOT',lastEventTeam='HOME',lastEventxCord='-77',lastEventyCord='18',timeSinceLastEvent='36',shotRebound='0',distanceFromLastEvent='20',speedFromLastEvent='0.5',shotAnglePlusRebound='1',shotAnglePlusReboundSpeed='.1',shotAngleReboundRoyalRoad='0')
    u=dict(eventId=12,typeDescKey='missed-shot');v=dict(eventId=22,typeDescKey='shot-on-goal');p=[u,v]
    return a,b,u,v,p
def link(change_a=None,change_b=None,intervening=False,reverse=False):
    a,b,u,v,p=example();a.update(change_a or {});b.update(change_b or {})
    if intervening:p.insert(1,dict(eventId=100,typeDescKey='hit'))
    if reverse:p.reverse()
    return successor_link(a,b,u,v,p,{x['eventId']:i for i,x in enumerate(p)},'MTL','TBL')
class Tests(unittest.TestCase):
 def test_sog(self):
    for k,n in [('SHOT','1.0'),('GOAL','1'),('MISS','0')]:self.assertEqual(observed_sog({'event':k,'shotWasOnGoal':n}),int(float(n)))
 def test_wrong_sog(self):
    with self.assertRaises(ValueError):observed_sog({'event':'MISS','shotWasOnGoal':'1'})
 def test_known_types(self):
    for a,b in TYPES.items():self.assertEqual(type_status(a,b),'AGREE')
 def test_blank_type(self):
    for typ in ('poke','bat','between-legs'):self.assertEqual(type_status('',typ),'MP_TYPE_BLANK')
 def test_both_missing(self):self.assertEqual(type_status('',None),'BOTH_TYPE_MISSING')
 def test_missing_official(self):self.assertEqual(type_status('WRIST',None),'NHL_TYPE_MISSING')
 def test_type_conflict(self):self.assertEqual(type_status('WRIST','snap'),'TYPE_CONFLICT')
 def test_unknown_type(self):self.assertEqual(type_status('OTHER','poke'),'UNMAPPED_MP_TYPE')
 def test_successor(self):
    d=link();self.assertEqual(d['status'],'VERIFIED_PREDECESSOR_FEATURE_CONFLICT');self.assertEqual(d['official_candidate_previous_category'],'MISS');self.assertTrue(all(d['checks'].values()));self.assertIsNone(d['recomputed_xg'])
 def test_wrong_time(self):self.assertIsNone(link(change_b={'timeSinceLastEvent':'35'})['official_candidate_previous_category'])
 def test_wrong_coordinates(self):self.assertIsNone(link(change_b={'lastEventxCord':'-78'})['official_candidate_previous_category'])
 def test_wrong_team(self):self.assertIsNone(link(change_b={'lastEventTeam':'AWAY'})['official_candidate_previous_category'])
 def test_wrong_previous_class(self):self.assertIsNone(link(change_b={'lastEventCategory':'FAC'})['official_candidate_previous_category'])
 def test_nonconsecutive_mp_id(self):self.assertIsNone(link(change_b={'id':'27'})['official_candidate_previous_category'])
 def test_intervening(self):
    d=link(intervening=True);self.assertEqual(d['status'],'INTERVENING_OFFICIAL_EVENTS_NO_DIRECT_LINK_PROVED');self.assertIsNone(d['official_candidate_previous_category'])
 def test_period_boundary(self):self.assertEqual(link(change_b={'period':'2'})['status'],'PERIOD_BOUNDARY_NO_DIRECT_LINK_PROVED')
 def test_official_reverse(self):
    with self.assertRaises(ValueError):link(reverse=True)
 def test_away_team(self):
    d=link(change_a={'teamCode':'TB'},change_b={'lastEventTeam':'AWAY'});self.assertEqual(d['status'],'VERIFIED_PREDECESSOR_FEATURE_CONFLICT')
 def test_does_not_mutate(self):
    a,b,u,v,p=example();saved=copy.deepcopy((a,b,u,v,p));successor_link(a,b,u,v,p,{12:0,22:1},'MTL','TBL');self.assertEqual((a,b,u,v,p),saved)
 def test_actual_regression(self):
    r=json.loads((HERE/'report.json').read_text());self.assertEqual(r['totals'],dict(reg_attempts=742,ot_attempts=17,reg_class_conflicts=13,verified_successor_feature_conflicts=2,reg_shot_type_gaps=8,reg_union_exposed_rows=23,games_reg_shadow_sog_matches_nhl=9,raw_rows_all_124_fields_unchanged=759))
    self.assertEqual(r['reg_exposure_xg'],dict(observed_outcome_label_conflict='0.59024',previous_event_model_feature_conflict='0.09843',shot_type_evidence_gap='1.06787',union='1.75654'))
    self.assertEqual(r['shot_type_comparison'],dict(AGREE=751,MP_TYPE_BLANK=8))
    self.assertEqual({x['nhl_type'] for g in r['games'].values() for x in g['shot_type_gaps']},{'poke','bat','between-legs'})
    for g in r['games'].values():
        self.assertEqual(g['published_reg_xg'],g['shadow_sum_frozen_published_reg_xg']);self.assertTrue(all(x=='0' for x in g['fixed_score_arithmetic_delta'].values()));self.assertIsNone(g['corrected_xg']);self.assertFalse(g['production_approved'])
        self.assertTrue(all(x['reg_shadow_matches_nhl'] for x in g['sog'].values()))
        self.assertEqual(len(g['regulation_exposure']),len({x['id'] for x in g['regulation_exposure']}))
    self.assertIsNone(r['corrected_xg']);self.assertFalse(r['production_approved']);self.assertEqual(r['new_accepted'],0);self.assertEqual(r['odds_papi_credits'],0)
if __name__=='__main__':unittest.main(verbosity=2)
