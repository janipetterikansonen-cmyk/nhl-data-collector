import unittest
from xg60_validate import validate_game

class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.teams=("BOS","TOR")
        self.goals={"BOS":1,"TOR":0}
        self.sog={"BOS":1,"TOR":1}
        self.rows=[dict(period=p,teamCode=t,event=e,shotID=str(i),xGoal=x,goal=int(e=="GOAL")) for i,(p,t,e,x) in enumerate([(1,"BOS","GOAL",.2),(2,"TOR","SHOT",.3),(3,"BOS","MISS",.1),(4,"TOR","GOAL",.9),(5,"TOR","GOAL",.8)])]
    def check(self): return validate_game(self.rows,self.teams,self.goals,self.sog)
    def test_excludes_overtime_and_shootout(self):
        r=self.check()
        for v in r["BOS"]: self.assertAlmostEqual(v,.3)
        for v in r["TOR"]: self.assertAlmostEqual(v,.3)
    def test_duplicate(self):
        self.rows.append(dict(self.rows[0]))
        with self.assertRaises(ValueError): self.check()
    def test_missing_period(self):
        self.rows.pop(2)
        with self.assertRaises(ValueError): self.check()
    def test_invalid_xg(self):
        for x in (float("nan"),-1,1.1):
            self.rows[0]["xGoal"]=x
            with self.assertRaises(ValueError): self.check()
    def test_sog_mismatch(self):
        self.sog["BOS"]=2
        with self.assertRaises(ValueError): self.check()
    def test_goal_mismatch(self):
        self.goals["BOS"]=0
        with self.assertRaises(ValueError): self.check()
    def test_goal_flag(self):
        self.rows[0]["goal"]=0
        with self.assertRaises(ValueError): self.check()
if __name__=="__main__": unittest.main()
