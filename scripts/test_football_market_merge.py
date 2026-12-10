import unittest
from football_market_merge import merge

class MergeTests(unittest.TestCase):
    def test_repeat_is_idempotent(self):
        a={"snapshot_id":"a","prices":[2,3,4]}
        b={"snapshot_id":"b","prices":[2,3,5]}
        first=merge([a],[a,b])
        self.assertEqual((first["added"],first["duplicates"]),(1,1))
        second=merge(first["rows"],[a,b])
        self.assertEqual((second["added"],second["duplicates"]),(0,2))
        self.assertEqual(first["rows"],second["rows"])
    def test_conflict_rejected(self):
        with self.assertRaises(ValueError):
            merge([{"snapshot_id":"a","prices":[2]}],[{"snapshot_id":"a","prices":[3]}])
