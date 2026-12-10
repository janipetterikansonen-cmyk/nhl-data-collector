import unittest
from datetime import datetime
from football_quota_guard import ZONE
from football_nhl_priority import admit

class PriorityTests(unittest.TestCase):
    def test_window(self):
        for hour, minute, expected in [(12,0,True),(12,14,True),(12,15,False),(11,59,False),(19,0,False),(5,0,False)]:
            with self.subTest(hour=hour,minute=minute):
                self.assertEqual(admit(datetime(2026,12,10,hour,minute,tzinfo=ZONE),False,True)[0],expected)
    def test_busy_or_unknown(self):
        now=datetime(2026,12,10,12,tzinfo=ZONE)
        for busy,verified in [(True,True),(None,True),(False,False),(False,None)]:
            self.assertFalse(admit(now,busy,verified)[0])
    def test_naive_time(self):
        self.assertFalse(admit(datetime(2026,12,10,12),False,True)[0])
