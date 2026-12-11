import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
import os
import football_production_pipeline as pipeline

class ProductionPipelineTests(unittest.TestCase):
    def test_disabled(self):
        with patch.object(pipeline,"run_candidate") as run:
            self.assertEqual(pipeline.run_football(".",None),(False,"production_disabled"))
            run.assert_not_called()

    def test_finalize_manifest_and_routing(self):
        with tempfile.TemporaryDirectory() as d:
            old=Path.cwd()
            try:
                os.chdir(d)
                root=Path(d).resolve()
                identity=("123","1","job","nonce")
                def run(kind,directory,ident,execute,finalize,archive,approved):
                    self.assertEqual(kind,"football")
                    self.assertEqual(ident,identity)
                    self.assertEqual(directory,root)
                    self.assertTrue(approved)
                    self.assertTrue(finalize())
                    return True,"collected"
                with patch.object(pipeline,"run_candidate",side_effect=run), patch.object(pipeline,"process") as process, patch.object(pipeline,"persist_candidate",return_value=True) as persist:
                    self.assertEqual(pipeline.run_football(root,identity,True),(True,"collected"))
                    process.assert_called_once()
                    persist.assert_called_once_with(root,["data/football/archive/market.json","data/football/archive/123-1/1/response.json","data/football/archive/123-1/1/metadata.json","data/football/archive/123-1/2/response.json","data/football/archive/123-1/2/metadata.json"],approved=True)
            finally:
                os.chdir(old)
