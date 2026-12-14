import unittest
from datetime import datetime, timezone, date
from football_repeat_candidate import admit_repeat, ZONE
from football_quota_guard import cycle, decide
from test_football_repeat_candidate import ledger

class CalendarTests(unittest.TestCase):
    def test_december_utc(self):
        for day,n in [(18,1),(21,2)]:
            now=datetime(2026,12,day,10,2,tzinfo=timezone.utc)
            self.assertTrue(admit_repeat(now,ledger(n),True,True)[0])
    def test_delayed_schedule(self):
        for minute in (15,30,59):
            now=datetime(2026,12,18,10,minute,tzinfo=timezone.utc)
            self.assertFalse(admit_repeat(now,ledger(),True,True)[0])
    def test_rollover(self):
        now=datetime(2026,12,27,12,2,tzinfo=ZONE)
        self.assertEqual(cycle(now.date())[0],date(2026,12,27))
        self.assertFalse(admit_repeat(now,ledger(3),True,True)[0])
        self.assertFalse(decide(now,10,now,0,date(2026,12,27),False)[0])
        self.assertFalse(decide(now,10,now,0,date(2026,11,27),True)[0])
    def test_january_closed(self):
        now=datetime(2027,1,1,12,2,tzinfo=ZONE)
        self.assertFalse(admit_repeat(now,ledger(),True,True)[0])
