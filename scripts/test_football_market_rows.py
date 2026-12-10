import unittest
from football_market_rows import market_rows

def fixture():
    stamp="2026-12-10T10:00:00Z"
    markets={}
    for mid,ids in (("101",("101","102","103")),("1010",("1010","1011"))):
        markets[mid]={"marketActive":True,"outcomes":{i:{"players":{"0":{"active":True,"price":2.5,"changedAt":stamp,"bookmakerChangedAt":stamp}}} for i in ids}}
    return {"fixtureId":"a","tournamentId":17,"startTime":"2026-12-10T15:00:00Z","bookmakerOdds":{"pinnacle":{"bookmakerIsActive":True,"suspended":False,"markets":markets}}}

class MarketTests(unittest.TestCase):
    def test_normalization_and_identity(self):
        args=(fixture(),"2026-12-10T12:00:00Z","abc",[17])
        rows=market_rows(*args)
        self.assertEqual(len(rows),2)
        for row in rows:
            self.assertAlmostEqual(sum(row["fair_probabilities"]),1)
            self.assertEqual(row["raw_sha256"],"abc")
        self.assertNotEqual(rows[0]["snapshot_id"],rows[1]["snapshot_id"])
        self.assertEqual(rows,market_rows(*args))
    def test_postkickoff_rejected(self):
        with self.assertRaises(ValueError):
            market_rows(fixture(),"2026-12-10T16:00:00Z","abc",[17])
    def test_wrong_league_rejected(self):
        with self.assertRaises(ValueError):
            market_rows(fixture(),"2026-12-10T12:00:00Z","abc",[18])
