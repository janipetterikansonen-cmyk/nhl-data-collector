import unittest
from unittest.mock import Mock
from football_lock_cas import change

class CasTests(unittest.TestCase):
    def test_success(self):
        b=Mock()
        b.read.return_value=("old",{"owner":None,"generation":0})
        b.compare_and_set.return_value=True
        self.assertTrue(change(b,"a","acquire"))
        b.compare_and_set.assert_called_once_with("old",{"owner":"a","generation":1})

    def test_conflict(self):
        b=Mock()
        b.read.return_value=("old",{"owner":None,"generation":0})
        b.compare_and_set.return_value=False
        self.assertFalse(change(b,"a","acquire"))
        b.compare_and_set.assert_called_once()

    def test_wrong_owner(self):
        b=Mock()
        b.read.return_value=("old",{"owner":"a","generation":1})
        self.assertFalse(change(b,"b","release"))
        b.compare_and_set.assert_not_called()

    def test_uncertain_write(self):
        b=Mock()
        b.read.return_value=("old",{"owner":"a","generation":1})
        b.compare_and_set.side_effect=TimeoutError
        self.assertFalse(change(b,"a","release"))
        b.compare_and_set.assert_called_once()
