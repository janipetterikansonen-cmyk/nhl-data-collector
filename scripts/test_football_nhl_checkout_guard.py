import os
import unittest
from pathlib import Path
from unittest.mock import patch
from football_nhl_live_candidate import run

class NHLCheckoutGuardTests(unittest.TestCase):
    def check_rejection(self, outputs, reason):
        with patch.dict(os.environ,{"GITHUB_RUN_ID":"1","GITHUB_RUN_ATTEMPT":"1"}), patch("football_nhl_live_candidate.subprocess.check_output",side_effect=outputs), patch("football_nhl_live_candidate.run_nhl") as pipeline, patch("requests.get") as request:
            with self.assertRaisesRegex(RuntimeError,reason):
                run(Path.cwd(),("1","1","job","nonce"),Path("unused"),approved=True)
            pipeline.assert_not_called()
            request.assert_not_called()

    def test_wrong_branch(self):
        self.check_rejection(["refs/heads/pilot"],"wrong_branch_before_request")

    def test_stale_main(self):
        self.check_rejection(["refs/heads/main","","old","new"],"stale_main_before_request")

    def test_dirty_main(self):
        self.check_rejection(["refs/heads/main","","same","same"," M file"],"dirty_checkout_before_request")
