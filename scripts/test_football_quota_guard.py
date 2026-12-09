import unittest
from datetime import date, datetime, timedelta
from football_quota_guard import cycle, decide, ZONE

class QuotaTests(unittest.TestCase):
    def test_cycles(self):
        for day,start,end in [
            (date(2026,12,26),date(2026,11,27),date(2026,12,27)),
            (date(2026,12,27),date(2026,12,27),date(2027,1,27)),
            (date(2027,1,1),date(2026,12,27),date(2027,1,27)),
            (date(2027,2,27),date(2027,2,27),date(2027,3,27)),
            (date(2028,2,29),date(2028,2,27),date(2028,3,27))]:
            with self.subTest(day=day):
                self.assertEqual(cycle(day),(start,end))

    def test_guard(self):
        now=datetime(2026,12,20,12,tzinfo=ZONE)
        start=date(2026,11,27)
        def check(used=100, football=10, observed=now, ledger=start, confirmed=True):
            return decide(now,used,observed,football,ledger,confirmed)
        self.assertEqual(check(),(True,"within_budget"))
        self.assertEqual(check(used=166),(True,"within_budget"))
        self.assertEqual(check(used=167),(False,"insufficient_reserve"))
        self.assertEqual(check(football=29),(False,"football_cap"))
        self.assertEqual(check(football=28),(True,"within_budget"))
        self.assertEqual(check(observed=now-timedelta(seconds=301)),(False,"stale_observation"))
        self.assertEqual(check(observed=now+timedelta(seconds=1)),(False,"stale_observation"))
        self.assertEqual(check(observed=None),(False,"missing_timezone_or_observation"))
        self.assertEqual(check(confirmed=False),(False,"unconfirmed_cycle"))
        self.assertEqual(check(ledger=date(2026,10,27)),(False,"unconfirmed_cycle"))
        self.assertEqual(check(used=-1),(False,"invalid_usage"))
        self.assertEqual(check(used=True),(False,"invalid_usage"))

if __name__=="__main__":
    unittest.main()
