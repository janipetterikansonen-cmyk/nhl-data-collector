import unittest
from unittest.mock import Mock
from football_locked_collection import collect_locked
from test_football_full_chain import Backend

class LockedCollectionTests(unittest.TestCase):
    def test_archive_path_and_finalize_under_lock(self):
        b=Backend()
        def execute(**kwargs):
            self.assertEqual(kwargs,{"activate":True,"archive_root":"test"})
            self.assertEqual(b.state["owner"],"a")
            return True,"collected"
        def finalize():
            self.assertEqual(b.state["owner"],"a")
            return True
        self.assertEqual(collect_locked(b,"a","test",execute,finalize),(True,"collected"))
        self.assertIsNone(b.state["owner"])
    def test_denial_not_reported_as_success(self):
        b=Backend()
        finalize=Mock()
        self.assertEqual(collect_locked(b,"a","test",Mock(return_value=(False,"denied")),finalize),(False,"denied"))
        finalize.assert_not_called()
    def test_failed_finalize_retains_lock(self):
        b=Backend()
        result=collect_locked(b,"a","test",Mock(return_value=(True,"collected")),Mock(side_effect=RuntimeError("write_failed")))
        self.assertEqual(result,(False,"work_failed_lock_retained"))
        self.assertEqual(b.state["owner"],"a")

    def test_unconfirmed_finalize_retains_lock(self):
        for value in (False,None):
            with self.subTest(value=value):
                b=Backend()
                result=collect_locked(b,"a","test",Mock(return_value=(True,"collected")),Mock(return_value=value))
                self.assertEqual(result,(False,"work_failed_lock_retained"))
                self.assertEqual(b.state["owner"],"a")
