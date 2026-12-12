import unittest
from datetime import datetime, timedelta
from football_conservative_policy import eligible, VALID_FROM
from football_quota_guard import ZONE

class ConservativePolicyTests(unittest.TestCase):
    def test_boundaries(self):
        now = datetime(2026,12,12,12,0,tzinfo=ZONE)
        account = dict(valid_from=VALID_FROM,valid_until=None,request_count=91,request_limit=250)
        base = dict(now=now,observed_at=now,account=account,reserved=24,previous_count=91,lock_verified=True,approved=True)
        cases = [
            ({}, True),
            (dict(approved=False), False),
            (dict(lock_verified=False), False),
            (dict(now=datetime(2026,12,27,0,0,tzinfo=ZONE)), False),
            (dict(account=dict(account,valid_from="changed")), False),
            (dict(account=dict(account,valid_until="changed")), False),
            (dict(account=dict(account,request_count=90)), False),
            (dict(observed_at=now-timedelta(seconds=301)), False),
            (dict(reserved=30), False),
            (dict(reserved=28), True),
            (dict(reserved=23), False),
            (dict(account=dict(account,request_count=119)), False),
            (dict(account=dict(account,request_count=118)), True),
            (dict(account=dict(account,request_limit=251)), False),
            (dict(previous_count=90), False),
        ]
        for changes, expected in cases:
            with self.subTest(changes=changes):
                self.assertEqual(eligible(**dict(base,**changes))[0],expected)
