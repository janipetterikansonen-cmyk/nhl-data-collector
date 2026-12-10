import unittest
from datetime import datetime,timedelta,timezone
from football_nhl_retry_policy import retry_allowed

class RetryTests(unittest.TestCase):
    def test_only_verified_pre_request_denial(self):
        s=datetime(2026,12,10,19,tzinfo=timezone.utc)
        n=s+timedelta(minutes=5)
        end=s+timedelta(hours=2)
        self.assertTrue(retry_allowed("lock_unavailable",0,True,n,s,end,0))
        for reason,count,verified,retries in [("lock_unavailable",1,True,0),("lock_unavailable",0,False,0),("work_failed_lock_retained",0,True,0),("lock_unavailable",0,True,1)]:
            self.assertFalse(retry_allowed(reason,count,verified,n,s,end,retries))
    def test_expired_or_near_next_slot(self):
        s=datetime(2026,12,10,19,tzinfo=timezone.utc)
        self.assertFalse(retry_allowed("lock_unavailable",0,True,s+timedelta(minutes=16),s,s+timedelta(hours=2),0))
        self.assertFalse(retry_allowed("lock_unavailable",0,True,s,s,s+timedelta(minutes=4),0))
