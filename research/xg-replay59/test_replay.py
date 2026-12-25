import copy, unittest
from replay import audit
T={'id':2026020001,'home':'ANA','away':'BOS'}
def play(eid,kind,team,period,sec,player,x,y):
 return {'eventId':eid,'typeDescKey':kind,'periodDescriptor':{'number':period,'periodType':'REG' if period<=3 else 'OT'},'timeInPeriod':f'{sec//60:02}:{sec%60:02}','details':{'eventOwnerTeamId':team,'shootingPlayerId':player,'xCoord':x,'yCoord':y}}
def row(sid,typ,team,period,sec,player,x,y,v):
 return {'shotID':str(sid),'event':typ,'teamCode':team,'period':str(period),'time':str(sec+(period-1)*1200),'shooterPlayerId':str(player),'xCord':str(x),'yCord':str(y),'xGoal':str(v),'goal':str(int(typ=='GOAL'))}
def fixtures():
 p={'id':T['id'],'gameState':'OFF','gameType':2,'homeTeam':{'abbrev':'ANA','id':1},'awayTeam':{'abbrev':'BOS','id':2},'plays':[play(1,'shot-on-goal',1,1,24,10,75,8),play(2,'goal',2,2,60,11,-78,9),play(3,'missed-shot',1,3,121,12,81,8),play(4,'goal',1,4,0,10,75,8)]}
 m=[row(10,'SHOT','ANA',1,24,10,75,8,'.02'),row(11,'GOAL','BOS',2,60,11,-78,9,'.2'),row(12,'MISS','ANA',3,121,12,81,8,'.01'),row(13,'GOAL','ANA',4,0,10,75,8,'.1')]
 return m,p
class Tests(unittest.TestCase):
 def check(self,mut=None,expected='SHADOW_ELIGIBLE_EXACT'):
  m,p=fixtures()
  if mut:mut(m,p)
  r=audit(T,m,p);self.assertEqual(r['status'],expected);self.assertFalse(r['production_approved']);return r
 def test_exact(self):self.assertEqual(self.check()['nhl_events'],3)
 def test_type_change(self):self.assertEqual(len(self.check(lambda m,p:m[0].update(event='MISS'),'SHADOW_ELIGIBLE_CLASSIFICATION_ONLY')['shot_miss_changes']),1)
 def test_missing(self):self.check(lambda m,p:m.pop(0),'HOLD')
 def test_duplicate(self):self.check(lambda m,p:m.append(copy.copy(m[0])),'HOLD')
 def test_duplicate_id(self):self.check(lambda m,p:m[2].update(shotID=m[0]['shotID']),'HOLD')
 def test_goal_conflict(self):self.check(lambda m,p:m[1].update(event='SHOT',goal='0'),'HOLD')
 def test_bad_goal_flag(self):self.check(lambda m,p:m[0].update(goal='1'),'HOLD')
 def test_player_change(self):self.check(lambda m,p:m[0].update(shooterPlayerId='99'),'HOLD')
 def test_coord(self):self.check(lambda m,p:m[0].update(xCord='76'),'HOLD')
 def test_xg(self):self.check(lambda m,p:m[0].update(xGoal='NaN'),'HOLD')
 def test_time_mode(self):self.check(lambda m,p:m[1].update(time='60'),'HOLD')
 def test_not_final(self):
  m,p=fixtures();p['gameState']='LIVE'
  with self.assertRaises(AssertionError):audit(T,m,p)
if __name__=='__main__':unittest.main()
