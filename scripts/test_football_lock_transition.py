import unittest
from football_lock_transition import transition, owner_id

class TransitionTests(unittest.TestCase):
    def test_acquire_release(self):
        free={"owner":None,"generation":0}
        held=transition(free,"a","acquire")
        self.assertEqual(held,{"owner":"a","generation":1})
        self.assertEqual(transition(held,"a","release"),{"owner":None,"generation":2})
        self.assertEqual(free["generation"],0)

    def test_wrong_owner(self):
        held={"owner":"a","generation":1}
        self.assertIsNone(transition(held,"b","release"))
        self.assertIsNone(transition(held,"b","acquire"))

    def test_unique_attempt_identity(self):
        self.assertNotEqual(owner_id("1","1","job","a"),owner_id("1","2","job","a"))
        self.assertNotEqual(owner_id("1","1","job","a"),owner_id("1","1","job","b"))

    def test_invalid_identity(self):
        with self.assertRaises(ValueError):
            owner_id("1","","job","a")
        with self.assertRaises(ValueError):
            transition({"owner":None,"generation":-1},"a","acquire")
