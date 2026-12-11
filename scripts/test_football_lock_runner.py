import unittest
from unittest.mock import Mock, patch
from football_lock_runner import run_locked

class RunnerTests(unittest.TestCase):
    def test_denial_and_uncertainty_never_collect(self):
        for status, reason in [("denied","lock_unavailable"),("uncertain","acquisition_unverified")]:
            with self.subTest(status=status), patch("football_lock_runner.change_status",return_value=status) as change:
                work=Mock()
                self.assertEqual(run_locked(Mock(),"football",work),(False,reason))
                work.assert_not_called()
                change.assert_called_once()
    @patch("football_lock_runner.change_status",side_effect=["confirmed","confirmed"])
    def test_both_collectors_use_same_protocol(self,change):
        backend=Mock()
        work=Mock()
        self.assertEqual(run_locked(backend,"nhl",work),(True,"completed"))
        self.assertEqual([c.args for c in change.call_args_list],[(backend,"nhl","acquire"),(backend,"nhl","release")])
        work.assert_called_once()
    @patch("football_lock_runner.change_status",return_value="confirmed")
    def test_work_failure_retains_lock(self,change):
        self.assertEqual(run_locked(Mock(),"football",Mock(side_effect=TimeoutError)),(False,"work_failed_lock_retained"))
        change.assert_called_once()
    @patch("football_lock_runner.change_status",side_effect=["confirmed","uncertain"])
    def test_release_failure_not_success(self,change):
        work=Mock()
        self.assertEqual(run_locked(Mock(),"nhl",work),(False,"release_unverified"))
        work.assert_called_once()
    @patch("football_lock_runner.change_status",return_value="confirmed")
    def test_system_exit_retains_lock(self,change):
        self.assertEqual(run_locked(Mock(),"football",Mock(side_effect=SystemExit(1))),(False,"work_failed_lock_retained"))
        change.assert_called_once()
