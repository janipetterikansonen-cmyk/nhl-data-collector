import unittest
from unittest.mock import patch
import football_history_probe as p

class HistoryTests(unittest.TestCase):
    def test_snapshots(self):
        def snap(t,price,active=True):
            return {"createdAt":"2026-11-27T"+t+"+00:00","price":price,"active":active}
        rows=[snap("19:46:00",2),snap("19:44:00",2,False),snap("19:43:00",1),snap("19:42:00",2.5),snap("19:45:00",3)]
        data={"fixtureId":p.FIXTURE,"bookmakers":{"pinnacle":{"markets":{"101":{"outcomes":{"101":{"players":{"0":rows}}}}}}}}
        out=p.inspect(data)
        self.assertEqual(out["101"]["prematch"],3)
        self.assertEqual(out["101"]["valid_active"],1)
        self.assertFalse(out["101"]["last_state_active"])
        self.assertEqual(out["1010"]["snapshots"],0)
        data["fixtureId"]="wrong"
        with self.assertRaises(ValueError): p.inspect(data)
    def test_quota_stop(self):
        with patch.object(p,"get") as get, patch.object(p,"parse_account",return_value={"request_limit":250,"remaining":149,"request_count":101}), patch.object(p.Path,"write_text"), patch("builtins.print"):
            with self.assertRaises(SystemExit): p.main()
            get.assert_called_once_with("account")
