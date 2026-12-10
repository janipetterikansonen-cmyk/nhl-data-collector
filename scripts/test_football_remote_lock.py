import unittest
from unittest.mock import Mock
import requests
from football_remote_lock import acquire, REF

class RemoteLockTests(unittest.TestCase):
    def test_created(self):
        sha="a"*40
        post=Mock(return_value=Mock(status_code=201))
        post.return_value.json.return_value={"ref":REF,"object":{"sha":sha}}
        self.assertTrue(acquire("owner/repo","fake",sha,post))
        self.assertEqual(post.call_args.kwargs["json"],{"ref":REF,"sha":sha})
        self.assertFalse(post.call_args.kwargs["allow_redirects"])

    def test_conflict_and_http_errors(self):
        for status in (401,403,409,422,429,500):
            with self.subTest(status=status):
                post=Mock(return_value=Mock(status_code=status))
                self.assertFalse(acquire("owner/repo","fake","a"*40,post))
                post.assert_called_once()

    def test_uncertain_response(self):
        for body in ({},{"ref":REF,"object":{"sha":"b"*40}},None):
            post=Mock(return_value=Mock(status_code=201))
            post.return_value.json.return_value=body
            self.assertFalse(acquire("owner/repo","fake","a"*40,post))

    def test_timeout_no_retry(self):
        post=Mock(side_effect=requests.Timeout)
        self.assertFalse(acquire("owner/repo","fake","a"*40,post))
        post.assert_called_once()

    def test_missing_credentials(self):
        post=Mock()
        self.assertFalse(acquire("owner/repo","","a"*40,post))
        post.assert_not_called()
