import unittest
from datetime import datetime,timedelta,timezone
from unittest.mock import Mock
from football_nhl_lock_adapter import rehearse_nhl
from football_nhl_retry_runner import run_with_retry
from football_locked_collection import collect_locked
from football_lock_cas import change
from test_football_full_chain import Backend

class JointRehearsal(unittest.TestCase):
    def test_nhl_recovers_after_football_releases(self):
        b=Backend()
        s=datetime(2026,12,10,19,tzinfo=timezone.utc)
        collect=Mock(return_value=True)
        persist=Mock(return_value=True)
        self.assertTrue(change(b,"football","acquire"))
        def wait():
            collect.assert_not_called()
            self.assertTrue(change(b,"football","release"))
        result=run_with_retry(lambda:rehearse_nhl(b,"nhl",collect,persist),lambda:(0,True),lambda:s+timedelta(minutes=5),wait,s,s+timedelta(hours=2))
        self.assertEqual(result,(True,"completed"))
        collect.assert_called_once()
        persist.assert_called_once()
        self.assertIsNone(b.state["owner"])
    def test_uncertain_nhl_save_blocks_football(self):
        b=Backend()
        self.assertEqual(rehearse_nhl(b,"nhl",lambda:True,lambda:False),(False,"work_failed_lock_retained"))
        execute=Mock()
        self.assertEqual(collect_locked(b,"football","test",execute,Mock()),(False,"lock_unavailable"))
        execute.assert_not_called()
