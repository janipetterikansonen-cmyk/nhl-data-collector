import unittest
from pathlib import Path
import ast
import re

ROOT=Path(__file__).resolve().parents[1]
class WorkflowCandidateTests(unittest.TestCase):
    def test_review_only_templates(self):
        for kind in ("nhl","football"):
            p=ROOT/"data/football"/(kind+"-production-workflow-candidate.yml")
            s=p.read_text()
            self.assertIn("contents: write",s)
            self.assertIn("NHL_SHARED_LOCK_APPROVED",s)
            self.assertIn("retention-days: 30",s)
            self.assertIn("actions/upload-artifact@v4",s)
            self.assertIn("if: failure() && !cancelled()",s)
            code=s.split("python - <<'PY'\n",1)[1].split("\n          PY",1)[0]
            ast.parse("\n".join(line[10:] for line in code.splitlines()))
            self.assertFalse((ROOT/".github/workflows"/p.name).exists())
            if kind=="football":
                self.assertIn("FOOTBALL_SHARED_LOCK_APPROVED",s)
                self.assertIn("actions: read",s)
                self.assertNotIn("schedule:",s)
            else:
                self.assertIn("name: NHL OddsPapi Collector",s)
                self.assertIn("0 19,21,23,1,3,5 * * *",s)
