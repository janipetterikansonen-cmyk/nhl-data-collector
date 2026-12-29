import copy, unittest
from baseline import summarize
from candidate import evaluate
H,A='NYR','CAR'
def data():
    r={"nhl_game_id":2026020999,"periods":{str(p):[0,0] for p in (1,2,3)},"home_60":0,"away_60":0,
       "official_payload":{"id":2026020999,"gameState":"OFF","gameType":2,"periodDescriptor":{"periodType":"REG"},
       "homeTeam":{"abbrev":H,"sog":3},"awayTeam":{"abbrev":A,"sog":3}}}
    rows=[{"shotID":str(p)+t,"homeTeamCode":H,"awayTeamCode":A,"period":str(p),"teamCode":t,
            "event":"SHOT","goal":"0","xGoal":"0.1"} for p in (1,2,3) for t in (H,A)]
    counts={H:3,A:3}
    det={"game":r["nhl_game_id"],"teams":[H,A],"full_mp_sog":counts.copy(),"reg_mp_sog":counts.copy(),
         "full_pbp_sog":counts.copy(),"full_landing_sog":counts.copy(),"goal_match":True,"mp_xg60":{H:0.3,A:0.3},
         **{k:[] for k in ('class_diff','mp_only','nhl_only','ambiguous','block_base_candidates','block_exact_candidates','time_candidates','shooter_candidates','coordinate_candidates')}}
    return rows,r,det
class GateTests(unittest.TestCase):
 def setUp(self):self.rows,self.r,self.d=data()
 def go(self,detail=True,source="abc",target="abc"):
    original=copy.deepcopy((self.rows,self.r,self.d))
    x=evaluate(self.rows,self.r,self.d if detail else None,source,target)
    self.assertEqual(original,(self.rows,self.r,self.d))
    self.assertFalse(x['diagnostic']['production_approved'])
    self.assertIsNone(x['diagnostic']['candidate_correction_xg'])
    return x
 def test_verified(self):
    x=self.go();self.assertEqual(x['legacy_record'],{'status':'verified',**summarize(self.rows,self.r)})
    self.assertEqual(x['diagnostic']['reason_codes'],[])
 def test_official_sog_mismatch(self):
    self.r['official_payload']['homeTeam']['sog']=4
    x=self.go();self.assertEqual(x['legacy_record']['status'],'rejected')
    self.assertIn('OFFICIAL_SOG_MISMATCH',x['diagnostic']['reason_codes'])
 def test_legacy_reject_unchanged(self):
    self.r['official_payload']['awayTeam']['sog']=2
    self.assertEqual(self.go()['legacy_record'],{'status':'rejected','reason':'Official shots on goal mismatch'})
 def test_duplicate(self):
    self.rows[1]['shotID']=self.rows[0]['shotID']
    self.assertEqual(self.go()['legacy_record']['reason'],'Duplicate or missing shotID')
 def test_wrong_team(self):
    self.rows[0]['homeTeamCode']='BOS'
    self.assertEqual(self.go()['legacy_record']['reason'],'Shot team mismatch')
 def test_nonfinite(self):
    self.rows[0]['xGoal']='nan'
    self.assertEqual(self.go()['legacy_record']['reason'],'Invalid xGoal')
 def test_wrong_period(self):
    self.rows[0]['period']='4'
    self.assertEqual(self.go()['legacy_record']['reason'],'Unexpected overtime')
 def test_goals(self):
    self.r['periods']['2']=[1,0]
    self.assertEqual(self.go()['legacy_record']['reason'],'Regulation goals mismatch')
 def test_missing(self):
    self.rows=[];x=self.go(False);self.assertEqual(x['legacy_record']['status'],'missing')
    self.assertIn('MP_ROWS_MISSING',x['diagnostic']['reason_codes'])
 def test_no_evidence(self):
    x=self.go(False);self.assertEqual(x['legacy_record']['status'],'verified')
    self.assertIn('EVENT_EVIDENCE_UNAVAILABLE',x['diagnostic']['reason_codes'])
 def test_source_mismatch(self):
    self.assertIn('SOURCE_VERSION_MISMATCH',self.go(source="def")['diagnostic']['reason_codes'])
 def test_wrong_event_id(self):
    self.d['game']+=1;x=self.go();self.assertEqual(x['legacy_record']['status'],'verified')
    self.assertEqual(x['diagnostic']['reason_codes'],['DIAGNOSTIC_ERROR'])
 def test_wrong_event_xg(self):
    self.d['mp_xg60'][H]=2
    self.assertEqual(self.go()['diagnostic']['reason_codes'],['DIAGNOSTIC_ERROR'])
 def test_summary_disagreement(self):
    self.d['full_landing_sog'][A]=2
    self.assertIn('NHL_SUMMARY_DIVERGENCE',self.go()['diagnostic']['reason_codes'])
 def test_event_class_no_override(self):
    e={'shotID':'1NYR','team':H,'xg':0.1}
    self.d['class_diff']=[[e,{}]]
    x=self.go();self.assertIn('EVENT_CLASS_MISMATCH',x['diagnostic']['reason_codes'])
    self.assertEqual(x['diagnostic']['mp_risk_xg'][H],0.1)
    self.assertEqual(x['legacy_record']['xg_home_60'],0.3)
 def test_risk_double_count(self):
    e={'shotID':'1NYR','team':H,'xg':0.1};self.d['class_diff']=[[e,{}]];self.d['mp_only']=[e]
    self.assertEqual(self.go()['diagnostic']['reason_codes'],['DIAGNOSTIC_ERROR'])
 def test_candidate_not_a_link(self):
    self.d['time_candidates']=[['x','y']]
    self.assertIn('TIME_CANDIDATE',self.go()['diagnostic']['reason_codes'])
 def test_snapshot_disagreement(self):
    self.d['full_landing_sog'][A]=2
    self.assertIn('NHL_SOURCE_SNAPSHOT_DIVERGENCE',self.go()['diagnostic']['reason_codes'])
if __name__=='__main__':unittest.main(verbosity=2)
