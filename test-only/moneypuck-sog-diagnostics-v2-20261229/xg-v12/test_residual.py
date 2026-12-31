import unittest,json
from decimal import Decimal as D
from residual import *
def event(t,player=1,x=42,y=5,team='MTL',event='MISS',p=1,xg=None):
    return dict(physical=(p,t,team,player,D(x),D(y)),period=p,team=team,teams=('MTL','TBL'),event=event,xg=None if xg is None else D(xg))
def fixture():
    mp={1:event(10,xg='.1'),2:event(20,player=2,xg='.2'),3:event(30,xg='.3')}
    nhl={10:event(10),20:event(20,player=3),30:event(30)}
    order=[dict(eventId=i,sortOrder=i) for i in nhl]
    return mp,nhl,order
class Tests(unittest.TestCase):
 def test_relation(self):
    a=event(20)
    self.assertEqual(relation(a,event(20,player=2)),'SHOOTER_ONLY')
    self.assertEqual(relation(a,event(27)),'CLOCK_ONLY')
    self.assertEqual(relation(a,event(20,x=43)),'COORDINATES_ONLY')
    self.assertIsNone(relation(a,event(31)))
    self.assertIsNone(relation(a,event(20,team='TBL')))
 def test_unique_shooter(self):
    mp,nhl,order=fixture();m=match(mp,nhl);r,b=audit_residual(mp,nhl,m,order)
    self.assertEqual(r[0]['status'],'ONE_FIELD_UNIQUE_CONTEXT_HYPOTHESIS');self.assertIsNone(r[0]['accepted_match']);self.assertIsNone(r[0]['corrected_xg'])
 def test_occupied_anchor(self):
    mp,nhl,order=fixture();del mp[2];nhl[20]=event(11,x=50);m=match(mp,nhl);r,b=audit_residual(mp,nhl,m,order);self.assertEqual(r[0]['status'],'ONLY_OCCUPIED_CANDIDATES')
 def test_competing_residual(self):
    mp,nhl,order=fixture();nhl[21]=event(21,player=2);order.insert(2,dict(eventId=21,sortOrder=21));m=match(mp,nhl);r,b=audit_residual(mp,nhl,m,order);self.assertTrue(all(x['status']!='ONE_FIELD_UNIQUE_CONTEXT_HYPOTHESIS' for x in r))
 def test_no_candidate(self):
    mp,nhl,order=fixture();del mp[2];m=match(mp,nhl);r,b=audit_residual(mp,nhl,m,order);self.assertEqual(r[0]['status'],'NO_CANDIDATE_WITHIN_RULES')
 def test_block_separate(self):
    mp,nhl,order=fixture();nhl[20]=event(20,player=2,x=60,event='BLOCK');m=match(mp,nhl);r,b=audit_residual(mp,nhl,m,order);self.assertFalse(r);self.assertEqual(b[0]['status'],'BLOCK_HYPOTHESIS_ONLY')
 def test_actual(self):
    r=json.loads((HERE/'report.json').read_text());self.assertEqual(r['original_34_counts'],{'residual_nhl_reg':19,'block_hypotheses':5,'near_reg_already_reported':1,'ONE_FIELD_UNIQUE_CONTEXT_HYPOTHESIS':1,'ONLY_OCCUPIED_CANDIDATES':3,'NO_CANDIDATE_WITHIN_RULES':11,'UNRESOLVED_FREE_CANDIDATES':4})
    self.assertEqual(r['hypothetical_additional_games'],[])
    self.assertEqual(r['games']['2026020437']['residual_nhl'][0]['status'],'ONE_FIELD_UNIQUE_CONTEXT_HYPOTHESIS')
    s=r['games']['2026020517']['residual_nhl'][0];self.assertEqual(s['status'],'UNRESOLVED_FREE_CANDIDATES');self.assertFalse(s['candidates'][0]['context']['mp_inside_exact_bracket']);self.assertEqual(s['candidates'][0]['other_strong_nhl_candidates'][0]['id'],962)
    self.assertTrue(all(g['status']=='HOLD_TEST_ONLY' and g['corrected_xg'] is None for g in r['games'].values()))
    self.assertEqual(r['accepted_matches'],0);self.assertEqual(r['odds_papi_credits'],0)
if __name__=='__main__':unittest.main(verbosity=2)
