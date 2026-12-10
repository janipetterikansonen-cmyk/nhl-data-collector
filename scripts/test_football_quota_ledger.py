import unittest
from datetime import date, datetime, timezone
from football_quota_ledger import validate, reserve

class LedgerTests(unittest.TestCase):
    def test_reservations(self):
        start=date(2026,11,27)
        now=datetime(2026,12,9,tzinfo=timezone.utc)
        ledger={"cycle_start":start.isoformat(),"baseline_reserved":26,"reservations":[]}
        first=reserve(ledger,start,"run-1",now)
        self.assertEqual(validate(first,start)[0],28)
        self.assertEqual(validate(ledger,start)[0],26)
        with self.assertRaises(ValueError):
            reserve(first,start,"run-1",now)
        with self.assertRaisesRegex(ValueError, "daily_cap"):
            reserve(first,start,"run-2",now)
        second=reserve(first,start,"run-2",now.replace(day=10))
        self.assertEqual(validate(second,start)[0],30)
        with self.assertRaises(ValueError):
            reserve(second,start,"run-3",now.replace(day=11))
        with self.assertRaises(ValueError):
            validate(second,date(2026,12,27))
        with self.assertRaises(ValueError):
            validate({**ledger,"baseline_reserved":True},start)
