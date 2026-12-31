import copy,json,unittest
from compare import *
def fixture():
    e=dict(eventId=1,typeDescKey='shot-on-goal',periodDescriptor={'number':1,'periodType':'REG'},timeInPeriod='01:01',details={'shootingPlayerId':123,'xCoord':30,'yCoord':3,'eventOwnerTeamId':8,'shotType':'wrist'})
    return {'payload':{'plays':[e]}}
class Tests(unittest.TestCase):
 def test_equal(self):
    a=fixture();self.assertEqual(event_changes(a,copy.deepcopy(a)),[])
 def test_class(self):
    a=fixture();b=copy.deepcopy(a);b['payload']['plays'][0]['typeDescKey']='missed-shot';self.assertTrue(event_changes(a,b)[0]['physical_or_class_or_type_change'])
 def test_metadata(self):
    a=fixture();b=copy.deepcopy(a);b['payload']['plays'][0]['details']['homeSOG']=2;self.assertFalse(event_changes(a,b)[0]['physical_or_class_or_type_change'])
 def test_missing(self):
    a=fixture();b={'payload':{'plays':[]}};self.assertIsNone(event_changes(a,b)[0]['after'])
 def test_duplicate(self):
    a=fixture();a['payload']['plays']*=2
    with self.assertRaises(ValueError):event_changes(a,fixture())
 def test_actual(self):
    r=json.loads((HERE/'report.json').read_text())
    self.assertEqual(r['fresh_nhl_receipts'],82);self.assertEqual(r['season_row_categories'],{'unchanged':51564,'shotid_only':506,'added':1276})
    for c,n,k,res in [('original_rejected',34,9,19),('recent_verified_control',7,5,1)]:
        s=r['summary'][c]
        self.assertEqual((s['games'],s['completed'],s['mp_rows_identical']),(n,n,n))
        self.assertEqual((s['official_sog_revision_games'],s['official_shot_event_change_games'],s['diagnostics_changed'],s['mp_games_xg_value_change']),(0,0,0,0))
        self.assertEqual((s['structural_before'],s['structural_after'],s['residual_nhl_reg_before'],s['residual_nhl_reg_after']),(k,k,res,res))
    self.assertTrue(all(g['status']=='HOLD_TEST_ONLY' and g['corrected_xg'] is None for g in r['games'].values()))
    self.assertEqual(r['new_accepted'],0);self.assertEqual(r['odds_papi_credits'],0)
if __name__=='__main__':unittest.main(verbosity=2)
