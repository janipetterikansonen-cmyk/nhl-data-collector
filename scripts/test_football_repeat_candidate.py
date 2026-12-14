import unittest
from datetime import datetime
from copy import deepcopy
from football_repeat_candidate import admit_repeat, ZONE, PILOT

def ledger(n=1):
    return {"cycle_start":"2026-11-27","status":"conservative_pilot_verified","baseline_reserved":24,
            "reservations":[{"run_id":r,"reserved":2,"reserved_at":s} for r,s in [
                (PILOT,"2026-12-14T10:01:52+00:00"),("second","2026-12-18T10:02:00+00:00"),("third","2026-12-21T10:02:00+00:00")][:n]]}

class RepeatTests(unittest.TestCase):
    def check(self, expected, day=18, hour=12, minute=2, data=None, approved=True, locked=True, tz=ZONE):
        self.assertEqual(admit_repeat(datetime(2026,12,day,hour,minute,tzinfo=tz),ledger() if data is None else data,approved,locked)[0],expected)
    def test_slots(self):
        self.check(True)
        self.check(True,day=21,data=ledger(2))
    def test_time_boundaries(self):
        for h,m,ok in [(11,59,False),(12,0,True),(12,14,True),(12,15,False),(13,0,False)]:
            with self.subTest(h=h,m=m): self.check(ok,hour=h,minute=m)
    def test_wrong_days(self):
        for day in (14,17,19,20,22,27):
            with self.subTest(day=day): self.check(False,day=day)
    def test_approval_lock(self):
        self.check(False,approved=False)
        self.check(False,locked=False)
        self.check(False,tz=None)
    def test_totals(self):
        for n in (0,2,3): self.check(False,data=ledger(n))
        self.check(False,day=21,data=ledger())
        self.check(False,day=21,data=ledger(3))
    def test_invalid_ledger(self):
        for key,value in [("cycle_start","2026-10-27"),("status","pending"),("baseline_reserved",25),("reservations",None)]:
            d=ledger();d[key]=value
            with self.subTest(key=key): self.check(False,data=d)
        d=ledger();d["reservations"][0]["run_id"]="unknown";self.check(False,data=d)
        d=ledger();d["reservations"][0]["reserved"]=1;self.check(False,data=d)
        d=ledger(2);d["reservations"][1]["run_id"]=PILOT;self.check(False,day=21,data=d)

if __name__=="__main__":
    unittest.main()
