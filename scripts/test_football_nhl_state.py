import unittest
from unittest.mock import Mock
from football_nhl_state import nhl_state, ACTIVE

def response(total=0, runs=None, code=200):
    return Mock(status_code=code,json=lambda:{"total_count":total,"workflow_runs":runs or []})

class NHLStateTests(unittest.TestCase):
    def test_completed(self):
        get=Mock(return_value=response())
        self.assertEqual(nhl_state("owner/repo","fake",get),(False,True))
        self.assertEqual([c.kwargs["params"]["status"] for c in get.call_args_list],list(ACTIVE))
    def test_active(self):
        for status in ACTIVE:
            def get(*args, **kwargs):
                return response(1,[{"status":status}]) if kwargs["params"]["status"]==status else response()
            self.assertEqual(nhl_state("owner/repo","fake",get),(True,True))
    def test_unknown(self):
        for r in (Mock(status_code=200,json=lambda:{}),response(101),response(0,[{"status":"queued"}]),response(1,[{"status":"completed"}])):
            self.assertEqual(nhl_state("owner/repo","fake",Mock(return_value=r)),(None,False))
        self.assertEqual(nhl_state("owner/repo","",Mock()),(None,False))
    def test_http_failure(self):
        self.assertEqual(nhl_state("owner/repo","fake",Mock(return_value=response(code=403))),(None,False))
    def test_large_active_history(self):
        get=Mock(return_value=response(101,[{"status":"queued"}]*100))
        self.assertEqual(nhl_state("owner/repo","fake",get),(True,True))
    def test_later_query_failure(self):
        get=Mock(side_effect=[response(),response(code=503)])
        self.assertEqual(nhl_state("owner/repo","fake",get),(None,False))
