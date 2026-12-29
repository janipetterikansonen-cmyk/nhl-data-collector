import copy,sys,pathlib,unittest
from decimal import Decimal
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent.parent))
from resolver import *
def event(uid,o,t,player=1,x=10,y=0,kind="SHOT",club="NYR",p=1,mp=True):
    e=dict(uid=uid,order=o,period=p,time=t,team=club,player=player,jersey=player,x=x,y=y,event=kind)
    if mp:e["xg"]=Decimal("0.1")
    return e
def fixture():
    m=[event("a",1,100,x=20),event("b",2,110),event("c",3,120,x=30)]
    n=[event(1,1,100,x=20,mp=False),event(2,2,110,mp=False),event(3,3,120,x=30,mp=False)]
    return m,n
class Tests(unittest.TestCase):
 def setUp(self):self.m,self.n=fixture()
 def go(self):
    orig=copy.deepcopy((self.m,self.n));r=resolve(self.m,self.n)
    self.assertEqual(orig,(self.m,self.n));self.assertFalse(r["production_approved"]);self.assertIsNone(r["xg_correction"])
    self.assertTrue(all(not c["accepted"] and c["xg_correction"] is None for c in r["candidates"]))
    return r
 def test_exact(self):self.assertEqual(self.go()["same_class"],3)
 def test_class(self):
    self.n[1]["event"]="MISS";r=self.go()
    self.assertEqual(len(r["class_conflicts"]),1)
    self.assertTrue(r["sog_accounting"]["class_only_explains_all_event_differences"])
    self.assertEqual(r["sog_accounting"]["exact_class_delta"],{"NYR":-1})
 def test_time_one(self):
    self.n[1]["time"]=111;r=self.go()
    self.assertEqual(r["candidates"][0]["status"],"HOLD_CONTEXT_CANDIDATE")
 def test_time_seven(self):
    self.n[1]["time"]=117;r=self.go()
    self.assertEqual(r["candidates"][0]["status"],"HOLD_EXTENDED_TIME_SENSITIVITY")
 def test_order_cross(self):
    self.n[1]["time"]=111;self.n[1]["order"]=4;r=self.go()
    self.assertEqual(r["candidates"][0]["status"],"HOLD_UNCONFIRMED_CONTEXT")
 def test_no_anchor(self):
    self.n[0]["time"]=99
    self.assertEqual(self.go()["candidates"][0]["status"],"HOLD_UNCONFIRMED_CONTEXT")
 def test_shooter(self):
    self.n[1]["player"]=2
    self.assertEqual(self.go()["candidates"][0]["rule"],"SHOOTER")
 def test_coordinate(self):
    self.n[1]["x"]=11
    self.assertEqual(self.go()["candidates"][0]["rule"],"COORDINATE")
 def test_two_fields(self):
    self.n[1]["player"]=2;self.n[1]["x"]=11
    self.assertFalse(self.go()["candidates"])
 def test_block(self):
    self.n[1]["event"]="BLOCK";self.n[1]["x"]=15
    self.assertEqual(self.go()["candidates"][0]["status"],"HOLD_BLOCK_CLASSIFICATION")
 def test_period(self):
    self.n[1]["period"]=2;self.n[1]["time"]=1310
    self.assertFalse(self.go()["candidates"])
 def test_team(self):
    self.n[1]["team"]="CAR"
    self.assertFalse(self.go()["candidates"])
 def test_distant(self):
    self.n[1]["time"]=140
    self.assertFalse(self.go()["candidates"])
 def test_competing_full_population(self):
    self.n[1]["time"]=111
    # a matched source event has the same player/coordinate within the 10s window.
    self.n[0]["time"]=105;self.m[0]["time"]=105;self.n[0]["x"]=10;self.m[0]["x"]=10
    r=self.go();self.assertEqual(r["candidates"][0]["status"],"HOLD_COMPETING_EVENT")
 def test_equal_counts_hide_missing(self):
    self.n[1]["player"]=2;self.n[1]["x"]=11
    self.assertTrue(self.go()["sog_accounting"]["count_equal_not_event_proof"])
 def test_duplicate(self):
    self.m[1]["uid"]="a"
    with self.assertRaises(ValueError):self.go()
 def test_duplicate_order(self):
    self.n[1]["order"]=1
    with self.assertRaises(ValueError):self.go()
 def test_ambiguous(self):
    self.m.append(event("d",4,110));r=self.go()
    self.assertEqual(r["ambiguous_groups"],1)
    self.assertEqual(r["exact_pairs"],2)
 def test_goal_not_fuzzy(self):
    self.m[1]["event"]=self.n[1]["event"]="GOAL";self.n[1]["time"]=111
    self.assertFalse(self.go()["candidates"])
 def test_class_not_time_equivalent(self):
    self.n[1]["time"]=111;self.n[1]["event"]="MISS"
    self.assertFalse(self.go()["candidates"])
 def test_no_double_count(self):
    self.n[1]["time"]=111;self.n.append(event(4,4,112,mp=False))
    r=self.go();self.assertEqual(r["candidate_mp_xg_mass"],"0.1")
    self.assertTrue(all(c["status"]=="HOLD_OVERLAPPING_HYPOTHESES" for c in r["candidates"]))
 def test_prior_class(self):
    self.n[1]["event"]="MISS"
    old={"classification_diffs":[[[2,1,110,"NYR",1,"SHOT"],[2,1,110,"NYR",1,"MISS"]]],"unmatched":[],"ambiguous":[]}
    self.assertEqual(resolve(self.m,self.n,old)["class_conflicts"][0]["prior"],"PRIOR_CLASS_CONFLICT_RECORDED")
if __name__=="__main__":unittest.main(verbosity=2)
