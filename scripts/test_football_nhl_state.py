import unittest
from unittest.mock import Mock
from football_nhl_state import nhl_state

class NHLStateTests(unittest.TestCase):
    def test_completed(self):
        get=Mock(return_value=Mock(status_code=200,json=lambda:{"total_count":1,"workflow_runs":[{"status":"completed"}]}))
        self.assertEqual(nhl_state("owner/repo","fake",get),(False,True))
    def test_active(self):
        for status in ("queued","in_progress","waiting","pending","requested"):
            get=Mock(return_value=Mock(status_code=200,json=lambda:{"total_count":1,"workflow_runs":[{"status":status}]}))
            self.assertEqual(nhl_state("owner/repo","fake",get),(True,True))
    def test_unknown(self):
        for data in ({},{"total_count":101,"workflow_runs":[{"status":"completed"}]},{"total_count":0,"workflow_runs":[]}):
            get=Mock(return_value=Mock(status_code=200,json=lambda:data))
            self.assertEqual(nhl_state("owner/repo","fake",get),(None,False))
        self.assertEqual(nhl_state("owner/repo","",Mock()),(None,False))
    def test_http_failure(self):
        self.assertEqual(nhl_state("owner/repo","fake",Mock(return_value=Mock(status_code=403))),(None,False))
