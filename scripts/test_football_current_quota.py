import unittest
from datetime import datetime
from football_quota_guard import decide, cycle, ZONE

class CurrentQuotaTests(unittest.TestCase):
    def test_december_balance_and_reserve_boundaries(self):
        now=datetime(2026,12,11,12,tzinfo=ZONE)
        start=cycle(now.date())[0]
        self.assertEqual(decide(now,85,now,11,start,True),(True,"within_budget"))
        self.assertEqual(decide(now,85,now,11,start,False),(False,"unconfirmed_cycle"))
        self.assertEqual(decide(now,112,now,11,start,True),(True,"within_budget"))
        self.assertEqual(decide(now,113,now,11,start,True),(False,"insufficient_reserve"))
        self.assertEqual(decide(now,85,now,29,start,True),(False,"football_cap"))
