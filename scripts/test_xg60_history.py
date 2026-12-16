import unittest
from datetime import date,datetime,timezone
from xg60_history import regulation_history,forecast_regulation
class RegulationTests(unittest.TestCase):
    def setUp(self):
        self.games={(t,str(2026020000+i)):(date(2026,11,1),(9.,9.)) for t in ("BOS","TOR") for i in range(30)}
        self.shots={k:((3.,2.) if k[0]=="BOS" else (2.,3.)) for k in self.games}
    def test_replaces_all_situations(self):
        h=regulation_history(self.games,self.shots)
        self.assertEqual(len(h),60)
        self.assertEqual(h["BOS","2026020000"][1],(3.,2.))
        self.assertEqual(self.games["BOS","2026020000"][1],(9.,9.))
    def test_missing(self):
        self.shots.pop(next(iter(self.shots)))
        with self.assertRaises(ValueError): regulation_history(self.games,self.shots)
    def test_invalid(self):
        for v in ((float("nan"),1),(-1,1),(1,)):
            s=dict(self.shots);s[next(iter(s))]=v
            with self.assertRaises(ValueError): regulation_history(self.games,s)
    def test_forecast(self):
        now=datetime(2026,12,1,12,tzinfo=timezone.utc)
        start=datetime(2026,12,2,1,tzinfo=timezone.utc)
        r=forecast_regulation(self.games,self.shots,"BOS","TOR",start,now,now)
        self.assertAlmostEqual(r["lambda_home"],3*1.00869)
        self.assertAlmostEqual(r["lambda_away"],2*.88508978)
        self.assertEqual(len(r["home_history"]),30)
if __name__=="__main__":unittest.main()
