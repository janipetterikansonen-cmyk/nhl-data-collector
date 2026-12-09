import unittest
from unittest.mock import patch
import football_fixture_probe as p

class FixtureTests(unittest.TestCase):
    def test_selection(self):
        def row(fid,league=17,**kw):
            return dict({"fixtureId":fid,"sportId":10,"statusId":2,"hasOdds":True,"tournamentId":league,"participant1Name":"A","participant2Name":"B","startTime":"2026-11-28T15:00:00Z","trueStartTime":"2026-11-28T15:01:00Z"},**kw)
        rows=[row("b"),row("a"),row("c"),row("a"),row("d",18),row("e",35),row("f",34,statusId=1),row("g",8,hasOdds=False),row("h",23,sportId=15),row("i",34,startTime="2026-12-03T15:00:00Z")]
        self.assertEqual([x["fixtureId"] for x in p.select(rows)],["a","b","d","e"])
    def test_blocked(self):
        with patch.object(p,"get") as get, patch.object(p.Path,"write_text"), patch("builtins.print"):
            with self.assertRaises(SystemExit): p.main()
            get.assert_not_called()
