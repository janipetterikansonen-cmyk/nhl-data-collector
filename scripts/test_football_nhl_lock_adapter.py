import unittest
from unittest.mock import Mock
from football_nhl_lock_adapter import rehearse_nhl
from football_locked_collection import collect_locked
from test_football_full_chain import Backend

class NHLAdapterTests(unittest.TestCase):
    def test_nhl_priority_during_collection(self):
        b=Backend()
        football=Mock()
        def collect():
            self.assertEqual(collect_locked(b,"football","test",football,Mock()),(False,"lock_unavailable"))
            return True
        self.assertEqual(rehearse_nhl(b,"nhl",collect,lambda:True),(True,"completed"))
        football.assert_not_called()
        self.assertIsNone(b.state["owner"])
    def test_failed_save_retains_lock(self):
        b=Backend()
        self.assertEqual(rehearse_nhl(b,"nhl",lambda:True,lambda:False),(False,"work_failed_lock_retained"))
        self.assertEqual(b.state["owner"],"nhl")
    def test_denied_lock_prevents_collection(self):
        b=Backend()
        b.state={"owner":"football","generation":1}
        collect=Mock()
        persist=Mock()
        self.assertEqual(rehearse_nhl(b,"nhl",collect,persist),(False,"lock_unavailable"))
        collect.assert_not_called()
        persist.assert_not_called()
