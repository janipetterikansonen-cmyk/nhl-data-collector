import unittest
from unittest.mock import Mock, patch
from football_lock_runner import run_locked

class RunnerTests(unittest.TestCase):
    @patch("football_lock_runner.change",return_value=False)
    def test_denied_never_calls_collector(self,change):
        work=Mock()
        self.assertEqual(run_locked(Mock(),"football",work),(False,"lock_unavailable"))
        work.assert_not_called()
        change.assert_called_once()

    @patch("football_lock_runner.change",side_effect=[True,True])
    def test_both_collectors_use_same_protocol(self,change):
        backend=Mock()
        work=Mock()
        self.assertEqual(run_locked(backend,"nhl",work),(True,"completed"))
        self.assertEqual([c.args for c in change.call_args_list],[(backend,"nhl","acquire"),(backend,"nhl","release")])
        work.assert_called_once()

    @patch("football_lock_runner.change",return_value=True)
    def test_work_failure_retains_lock(self,change):
        self.assertEqual(run_locked(Mock(),"football",Mock(side_effect=TimeoutError)),(False,"work_failed_lock_retained"))
        change.assert_called_once()

    @patch("football_lock_runner.change",side_effect=[True,False])
    def test_release_failure_not_success(self,change):
        work=Mock()
        self.assertEqual(run_locked(Mock(),"nhl",work),(False,"release_unverified"))
        work.assert_called_once()

    @patch("football_lock_runner.change",return_value=True)
    def test_system_exit_retains_lock(self,change):
        self.assertEqual(run_locked(Mock(),"football",Mock(side_effect=SystemExit(1))),(False,"work_failed_lock_retained"))
        change.assert_called_once()
