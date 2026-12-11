import unittest
from unittest.mock import Mock, patch
import football_production_entrypoint as entry

class ProductionEntrypointTests(unittest.TestCase):
    def test_disabled_has_no_side_effects(self):
        with patch.object(entry,"GitBackend") as backend:
            collect,persist=Mock(),Mock()
            self.assertEqual(entry.run_candidate("nhl",".",("1","1","job","nonce"),collect,persist),(False,"production_disabled"))
            backend.assert_not_called()
            collect.assert_not_called()
            persist.assert_not_called()

    def test_routes_both_collectors(self):
        identity=("1","1","job","nonce")
        collect,persist=Mock(),Mock()
        with patch.object(entry,"GitBackend") as backend, patch.object(entry,"rehearse_nhl",return_value=(True,"completed")) as nhl, patch.object(entry,"collect_locked",return_value=(True,"collected")) as football:
            self.assertEqual(entry.run_candidate("nhl",".",identity,collect,persist,approved=True),(True,"completed"))
            backend.assert_called_with(".",entry.PRODUCTION_REF)
            nhl.assert_called_once_with(backend.return_value,"1:1:job:nonce",collect,persist)
            self.assertEqual(entry.run_candidate("football",".",identity,collect,persist,"archive",True),(True,"collected"))
            football.assert_called_once_with(backend.return_value,"1:1:job:nonce","archive",collect,persist)

    def test_invalid_configuration_blocks_backend(self):
        with patch.object(entry,"GitBackend") as backend:
            for kind,collect,persist in (("other",Mock(),Mock()),("football",Mock(),Mock()),("nhl",None,Mock())):
                with self.assertRaises(ValueError):
                    entry.run_candidate(kind,".",("1","1","job","nonce"),collect,persist,approved=True)
            backend.assert_not_called()
