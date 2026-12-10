import unittest
from unittest.mock import Mock
from football_lock_cas import change

class RecoveryTests(unittest.TestCase):
    def test_read_failure_blocks_write(self):
        b=Mock()
        b.read.side_effect=TimeoutError
        self.assertFalse(change(b,"new","acquire"))
        b.compare_and_set.assert_not_called()

    def test_crashed_owner_no_takeover(self):
        b=Mock()
        b.read.return_value=("v1",{"owner":"crashed","generation":1})
        self.assertFalse(change(b,"new","acquire"))
        self.assertFalse(change(b,"new","release"))
        b.compare_and_set.assert_not_called()

    def test_lost_ack_after_acquisition(self):
        b=Mock()
        state={"owner":None,"generation":0}
        b.read.side_effect=lambda:("v",dict(state))
        def commit_then_timeout(version,proposed):
            state.update(proposed)
            raise TimeoutError
        b.compare_and_set.side_effect=commit_then_timeout
        self.assertFalse(change(b,"a","acquire"))
        self.assertEqual(state["owner"],"a")
        self.assertFalse(change(b,"b","acquire"))
        b.compare_and_set.assert_called_once()

    def test_lost_ack_after_release(self):
        b=Mock()
        state={"owner":"a","generation":1}
        b.read.side_effect=lambda:("v",dict(state))
        def commit_then_timeout(version,proposed):
            state.update(proposed)
            raise TimeoutError
        b.compare_and_set.side_effect=commit_then_timeout
        self.assertFalse(change(b,"a","release"))
        self.assertIsNone(state["owner"])
        self.assertFalse(change(b,"a","release"))
        b.compare_and_set.assert_called_once()

    def test_malformed_state_blocks_write(self):
        b=Mock()
        b.read.return_value=("v",{"owner":None})
        self.assertFalse(change(b,"a","acquire"))
        b.compare_and_set.assert_not_called()
