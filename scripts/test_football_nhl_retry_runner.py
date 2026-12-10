import unittest
from unittest.mock import Mock
from datetime import datetime,timedelta,timezone
from football_nhl_retry_runner import run_with_retry

class RetryRunnerTests(unittest.TestCase):
    def test_single_retry(self):
        s=datetime(2026,12,10,19,tzinfo=timezone.utc)
        attempt=Mock(side_effect=[(False,"lock_unavailable"),(True,"completed")])
        self.assertEqual(run_with_retry(attempt,lambda:(0,True),lambda:s+timedelta(minutes=5),lambda:None,s,s+timedelta(hours=2)),(True,"completed"))
        self.assertEqual(attempt.call_count,2)
    def test_uncertain_denial_not_retried(self):
        s=datetime(2026,12,10,19,tzinfo=timezone.utc)
        attempt=Mock(return_value=(False,"lock_unavailable"))
        run_with_retry(attempt,lambda:(0,False),lambda:s,lambda:None,s,s+timedelta(hours=2))
        attempt.assert_called_once()
    def test_work_failure_not_retried(self):
        s=datetime(2026,12,10,19,tzinfo=timezone.utc)
        attempt=Mock(return_value=(False,"work_failed_lock_retained"))
        wait=Mock()
        run_with_retry(attempt,Mock(),lambda:s,wait,s,s+timedelta(hours=2))
        attempt.assert_called_once()
        wait.assert_not_called()
