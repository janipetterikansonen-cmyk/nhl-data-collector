import unittest
from unittest.mock import patch, Mock
from football_lock_runner import run_locked
import football_guarded_pilot as pilot

class CollectorLockTests(unittest.TestCase):
    @patch("football_lock_runner.change",return_value=False)
    @patch.object(pilot,"preflight")
    def test_denied_lock_prevents_actual_entrypoint(self,preflight,change):
        self.assertEqual(run_locked(Mock(),"football",lambda:pilot.execute(True)),(False,"lock_unavailable"))
        preflight.assert_not_called()

    @patch("football_lock_runner.change",side_effect=[True,True])
    @patch.object(pilot,"priority_check",return_value=(False,"nhl_busy_or_unknown"))
    @patch.object(pilot,"preflight")
    def test_priority_denial_under_lock(self,preflight,priority,change):
        results=[]
        self.assertEqual(run_locked(Mock(),"football",lambda:results.append(pilot.execute(True))),(True,"completed"))
        self.assertEqual(results,[(False,"nhl_busy_or_unknown")])
        preflight.assert_not_called()
