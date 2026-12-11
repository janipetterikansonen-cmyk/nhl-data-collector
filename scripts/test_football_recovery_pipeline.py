import tempfile
import unittest
import os
import hashlib
from pathlib import Path
from unittest.mock import patch
import football_production_pipeline as pipeline

class RecoveryPipelineTests(unittest.TestCase):
    def test_failed_candidate_bundle(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            old=Path.cwd()
            try:
                os.chdir(root)
                name="data/football/archive/123-1/1/response.json"
                p=root/name
                p.parent.mkdir(parents=True)
                p.write_bytes(b'{"synthetic":true}')
                dest=root/"backup"
                with patch.object(pipeline,"run_candidate",return_value=(False,"work_failed_lock_retained")):
                    self.assertEqual(pipeline.run_football(root,("123","1","job","nonce"),True,dest),(False,"work_failed_lock_retained"))
                self.assertEqual((dest/name).read_bytes(),p.read_bytes())
                import json
                self.assertEqual(json.loads((dest/"manifest.json").read_text())["files"][name],hashlib.sha256(p.read_bytes()).hexdigest())
            finally:
                os.chdir(old)

    def test_no_backup_for_denied_lock(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve()
            old=Path.cwd()
            try:
                os.chdir(root)
                dest=root/"backup"
                with patch.object(pipeline,"run_candidate",return_value=(False,"lock_unavailable")):
                    self.assertEqual(pipeline.run_football(root,("123","1","job","nonce"),True,dest),(False,"lock_unavailable"))
                self.assertFalse(dest.exists())
            finally:
                os.chdir(old)
