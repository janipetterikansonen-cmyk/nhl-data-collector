import copy,unittest
from collision_audit import sequence
def data():
    common=dict(period=1,event_type="SHOT",team="A",time="01:00",player=1,x=2,y=3)
    o=[dict(common,event_id=i,time=t) for i,t in ((4,"00:59"),(20,"01:00"),(19,"01:00"),(8,"01:01"))]
    f=[dict(x,event_id=i,xg_original=.1,xg_recalculated=.1) for i,x in enumerate(o,1)]
    op=[dict(eventId=x["event_id"],sortOrder=i,typeDescKey="shot-on-goal",details=dict(homeSOG=i,awaySOG=1,goalieInNetId=2,shotType="snap")) for i,x in enumerate(o,10)]
    fr=[dict(event_id=x["event_id"],event_idx=x["event_id"],event_team_type="home",event_goalie_id=2,secondary_type="snap",xg=.1) for x in f]
    return o,op,f,fr
class Tests(unittest.TestCase):
    def test_candidate(self):self.assertEqual(len(sequence(*data())),1)
    def test_wrong_order(self):
        o,op,f,fr=data();op[1]["sortOrder"]=op[2]["sortOrder"]
        with self.assertRaises(ValueError):sequence(o,op,f,fr)
    def test_swapped_key(self):
        o,op,f,fr=data();f[0]["time"]="01:01"
        with self.assertRaises(ValueError):sequence(o,op,f,fr)
    def test_missing(self):
        o,op,f,fr=data();f.pop(2);fr.pop(2)
        with self.assertRaises(ValueError):sequence(o,op,f,fr)
    def test_sog(self):
        o,op,f,fr=data();op[2]["details"]["homeSOG"]=op[1]["details"]["homeSOG"]
        with self.assertRaises(ValueError):sequence(o,op,f,fr)
    def test_xg(self):
        o,op,f,fr=data();f[1]["xg_recalculated"]=.3
        with self.assertRaises(ValueError):sequence(o,op,f,fr)
    def test_goalie(self):
        o,op,f,fr=data();fr[2]["event_goalie_id"]=9
        with self.assertRaises(ValueError):sequence(o,op,f,fr)
    def test_missing_anchor(self):
        o,op,f,fr=data()
        with self.assertRaises(ValueError):sequence(o[1:],op[1:],f[1:],fr[1:])
if __name__=="__main__":unittest.main()
