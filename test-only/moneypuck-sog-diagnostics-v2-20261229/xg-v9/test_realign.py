import unittest, copy, json
from realign import *
from realign import summarize
from test_detector import fixture, version, GID, T0, T1, nhl
from decimal import Decimal as D
def row(**kw):return version([fixture(**kw)])['games'][GID][int(kw.get('id',1))]
def pair(a,b):return match({1:a},{2:b})
def source():
    _,r=nhl(kind='play-by-play')
    return dict(receipt=r,teams=['MTL','TBL'],payload=dict(homeTeam={'id':8,'abbrev':'MTL'},awayTeam={'id':14,'abbrev':'TBL'},rosterSpots=[{'playerId':1,'teamId':8}],plays=[dict(eventId=42,typeDescKey='shot-on-goal',periodDescriptor={'number':1,'periodType':'REG'},timeInPeriod='00:12',details=dict(shootingPlayerId=1,eventOwnerTeamId=8,xCoord=42,yCoord=5))]))
class Tests(unittest.TestCase):
 def test_renumber(self):
    a=pair(row(),row(id='2'));self.assertEqual(a['pairs'][0]['mode'],'EXACT_UNIQUE_PHYSICAL')
 def test_class_independent(self):
    a=pair(row(),row(event='SHOT',xGoal='.3'));s=summarize(a);self.assertEqual(s['regulation_class_conflicts'],1);self.assertEqual(s['exact_provider_xg_changes'],1);self.assertIsNone(s['corrected_xg'])
 def test_near(self):
    a=pair(row(),row(time='14',xCord='45',yCord='8'));self.assertEqual(a['pairs'][0]['mode'],'NEAR_UNIQUE_SUGGESTION_ONLY')
 def test_outside_time(self):self.assertEqual(len(pair(row(),row(time='15'))['pairs']),0)
 def test_outside_coord(self):self.assertEqual(len(pair(row(),row(xCord='46'))['pairs']),0)
 def test_shooter(self):self.assertEqual(len(pair(row(),row(shooterPlayerId='2'))['pairs']),0)
 def test_team(self):self.assertEqual(len(pair(row(),row(teamCode='TB'))['pairs']),0)
 def test_period(self):self.assertEqual(len(pair(row(),row(period='2',time='1212'))['pairs']),0)
 def test_swapped_ids(self):
    a={1:row(),2:row(time='20')};b={1:row(time='20'),2:row()};self.assertEqual([(x['left'],x['right']) for x in match(a,b)['pairs']],[(1,2),(2,1)])
 def test_duplicate_exact(self):
    a=match({1:row()},{2:row(),3:row()});self.assertFalse(a['pairs']);self.assertEqual(a['unmatched_left'][0]['candidates'],[2,3])
 def test_near_competition(self):
    a=match({1:row()},{2:row(time='11'),3:row(time='13')});self.assertFalse(a['pairs'])
 def test_anchor_competition(self):
    a=match({1:row(),2:row(time='13')},{3:row(),4:row(time='14')});self.assertEqual(len(a['pairs']),1);self.assertEqual(a['unmatched_left'][0]['id'],2)
 def test_missing_game(self):
    a=match({1:row()},{});self.assertEqual(len(a['unmatched_left']),1);self.assertFalse(a['pairs'])
 def test_missing_shooter_identity(self):
    a=pair(row(shooterPlayerId='0'),row(shooterPlayerId='0'));self.assertFalse(a['pairs']);self.assertEqual(a['unmatched_left'][0]['reason'],'INVALID_PHYSICAL_IDENTITY')
 def test_wrong_team_orientation(self):
    b=row();b['teams']=tuple(reversed(b['teams']))
    with self.assertRaises(ValueError):pair(row(),b)
 def test_ot_separate(self):
    a=pair(row(period='4',time='3612'),row(period='4',time='3612',event='SHOT'));s=summarize(a);self.assertEqual(s['ot_class_conflicts'],1);self.assertEqual(s['regulation_class_conflicts'],0)
 def test_official_coordinates(self):
    a=source();b,_=nhl_events(a);self.assertEqual(b[42]['physical'],row()['physical'])
 def test_official_block(self):
    a=source();e=a['payload']['plays'][0];e['typeDescKey']='blocked-shot';e['details'].update(reason='other-block');b,_=nhl_events(a);m=match({1:row()},b);self.assertEqual(m['pairs'][0]['right_class'],'BLOCK');self.assertIsNone(m['pairs'][0]['right_xg'])
 def test_blocker_roster(self):
    a=source();e=a['payload']['plays'][0];e['typeDescKey']='blocked-shot';e['details'].update(reason='blocked',blockingPlayerId=2);a['payload']['rosterSpots'].append({'playerId':2,'teamId':14});self.assertEqual(nhl_events(a)[0][42]['event'],'BLOCK');e['details']['reason']='teammate-blocked'
    with self.assertRaises(ValueError):nhl_events(a)
 def test_wrong_owner(self):
    a=source();a['payload']['plays'][0]['details']['eventOwnerTeamId']=14
    with self.assertRaises(ValueError):nhl_events(a)
 def test_missing_coordinate(self):
    a=source();del a['payload']['plays'][0]['details']['xCoord']
    with self.assertRaises(ValueError):nhl_events(a)
 def test_duplicate_nhl_event(self):
    a=source();a['payload']['plays']*=2
    with self.assertRaises(ValueError):nhl_events(a)
 def test_shootout_exclusion(self):
    a=source();e=copy.deepcopy(a['payload']['plays'][0]);e['periodDescriptor']={'number':5,'periodType':'SO'};a['payload']['plays'].append(e);r,n=nhl_events(a);self.assertEqual((len(r),n),(1,1))
 def test_no_xg_imputation(self):
    a=source();r,_=nhl_events(a);m=match({1:row()},r);self.assertIsNone(m['pairs'][0]['provider_xg_delta']);self.assertIsNone(m['pairs'][0]['corrected_xg'])
 def test_wrong_clock(self):
    with self.assertRaises(ValueError):stamp(1,'20:01')
 def test_actual_report(self):
    r=json.loads((Path(__file__).parent/'report.json').read_text());self.assertEqual(r['season_mapping'],dict(exact=52065,near_suggestions=0,unmatched_left=5,unmatched_right=520,renumbered_exact=0,exact_provider_xg_changes=0,shotid_only_v8=506));self.assertEqual((r['nine_latest_totals']['exact_regulation'],r['nine_latest_totals']['exact_ot'],r['nine_latest_totals']['regulation_class_conflicts']),(742,17,13));self.assertEqual(r['nine_latest_unmatched_nhl'],{'BLOCK':253,'SHOT':2});self.assertEqual(r['nine_latest_class_conflict_xg_exposure'],'0.59024');self.assertTrue(all(x['alignment_unchanged'] for x in r['nine'].values()));self.assertIsNone(r['corrected_xg']);self.assertEqual(r['new_accepted'],0)
 def test_deterministic(self):
    a={1:row(),2:row(time='30')};b={3:row(),4:row(time='30')};self.assertEqual(match(a,b),match(dict(reversed(list(a.items()))),dict(reversed(list(b.items())))))
if __name__=='__main__':unittest.main(verbosity=2)
