import ast
import unittest
from pathlib import Path

class ConservativeWorkflowTests(unittest.TestCase):
    def test_manual_candidate(self):
        root=Path(__file__).resolve().parents[1]
        s=(root/"data/football/conservative-production-workflow-candidate.yml").read_text()
        for token in ("workflow_dispatch:", "approve_single_run:", "default: false", "inputs.approve_single_run == true", "github.run_attempt == 1", "vars.FOOTBALL_SHARED_LOCK_APPROVED == 'true'", "github.ref == 'refs/heads/football-oddspapi-pilot'", "conservative_approved=True", "PYTHONDONTWRITEBYTECODE: '1'", "cancel-in-progress: false", "retention-days: 30", "contents: write", "actions: read"):
            self.assertIn(token,s)
        self.assertNotIn("schedule:",s)
        self.assertNotIn("\n  push:",s)
        installed=(root/".github/workflows/football-conservative-production.yml").read_text()
        self.assertEqual(installed.splitlines()[1:],s.splitlines()[1:])
        code=s.split("python - <<'PY'\n",1)[1].split("\n          PY",1)[0]
        ast.parse("\n".join(line[10:] for line in code.splitlines()))
