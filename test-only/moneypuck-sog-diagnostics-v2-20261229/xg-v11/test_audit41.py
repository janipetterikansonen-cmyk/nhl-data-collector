import copy,json,unittest
from audit41 import *
from test_detector import fixture
def synthetic(mp_class='MISS',nhl_class='shot-on-goal',extra=None,landing_sog=None,mp_coord='42'):
    r=fixture(event=mp_class,goal='0',xCord=mp_coord)
    r.update(shotWasOnGoal='1' if mp_class=='SHOT' else '0',shotType='WRIST')
    _,v=mp_row(r)
    p=dict(eventId=42,sortOrder=1,typeDescKey=nhl_class,periodDescriptor={'number':1,'periodType':'REG'},timeInPeriod='00:12',details=dict(shootingPlayerId=1,eventOwnerTeamId=8,xCoord=42,yCoord=5,shotType='wrist'))
    plays=[p]+([extra] if extra else [])
    sog=sum(x['typeDescKey']=='shot-on-goal' for x in plays)
    pbp=dict(teams=['MTL','TBL'],sog=[sog,0],receipt={'kind':'play-by-play'},payload=dict(homeTeam={'id':8,'abbrev':'MTL'},awayTeam={'id':14,'abbrev':'TBL'},rosterSpots=[{'playerId':1,'teamId':8}],plays=plays))
    l=dict(teams=['MTL','TBL'],sog=[sog if landing_sog is None else landing_sog,0])
    return {1:r},{1:v},l,pbp
class Tests(unittest.TestCase):
 def test_exact_shadow(self):
    a=classify(*synthetic());self.assertTrue(a['label_only_structural_candidate']);self.assertEqual(a['exposure_counts'],{'exact_shot_miss_conflict':1});self.assertIsNone(a['corrected_xg'])
 def test_endpoint_conflict(self):
    a=classify(*synthetic(landing_sog=0));self.assertTrue(a['shadow_reg_sog_matches']);self.assertFalse(a['label_only_structural_candidate'])
 def test_near_never_promoted(self):
    a=classify(*synthetic(mp_coord='43'));self.assertFalse(a['complete_reg_exact_unblocked_mapping']);self.assertFalse(a['label_only_structural_candidate']);self.assertEqual(a['exposure_counts'],{'near_suggestion_not_exact':1})
 def test_equal_counts_missing_miss(self):
    raw,mp,l,p=synthetic(mp_class='SHOT');e=copy.deepcopy(p['payload']['plays'][0]);e.update(eventId=43,sortOrder=2,typeDescKey='missed-shot',timeInPeriod='00:18');p['payload']['plays'].append(e);a=classify(raw,mp,l,p);self.assertTrue(a['shadow_reg_sog_matches']);self.assertFalse(a['label_only_structural_candidate'])
 def test_block_not_missing_unblocked(self):
    raw,mp,l,p=synthetic(mp_class='SHOT');e=copy.deepcopy(p['payload']['plays'][0]);e.update(eventId=43,sortOrder=2,typeDescKey='blocked-shot',timeInPeriod='00:18');e['details']['reason']='other-block';p['payload']['plays'].append(e);a=classify(raw,mp,l,p);self.assertTrue(a['label_only_structural_candidate']);self.assertEqual(a['counts']['unmatched_nhl_block'],1)
 def test_immutable(self):
    args=synthetic();old=copy.deepcopy(args);classify(*args);self.assertEqual(args,old)
 def test_actual_cohorts(self):
    r=json.loads((HERE/'report.json').read_text());a,b=r['summary']['original_rejected'],r['summary']['recent_verified_control']
    self.assertEqual((a['games'],a['diagnostic_completed'],b['games'],b['diagnostic_completed']),(34,34,7,7))
    self.assertEqual((a['reg_mp_rows'],a['reg_nhl_unblocked'],a['counts']['exact_reg']),(2816,2818,2798))
    self.assertEqual((a['complete_reg_exact_unblocked_mapping'],a['all_official_full_sog_agree'],a['shadow_reg_sog_matches'],a['label_only_structural_candidate']),(12,28,22,9))
    self.assertEqual((b['label_only_structural_candidate'],b['shadow_reg_sog_matches']),(5,6))
    self.assertEqual(a['exposure_counts'],{'unmatched_mp':17,'exact_shot_miss_conflict':27,'verified_previous_event_conflict':7,'shot_type_gap':29,'near_suggestion_not_exact':1})
    self.assertEqual((a['union_exposed_rows'],a['union_exposure_xg'],b['union_exposed_rows'],b['union_exposure_xg']),(80,'8.11563',1,'0.0782'))
    self.assertEqual({int(g) for g,x in r['games'].items() if x['cohort']=='original_rejected' and x['label_only_structural_candidate']}, {2026020445,2026020447,2026020450,2026020451,2026020458,2026020459,2026020528,2026020540,2026020542})
    self.assertTrue(all(x['status']=='HOLD_TEST_ONLY' and x['corrected_xg'] is None and not x['production_approved'] for x in r['games'].values()))
    self.assertEqual(r['new_accepted'],0);self.assertEqual(r['odds_papi_credits'],0)
if __name__=='__main__':unittest.main(verbosity=2)
