import unittest
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch
from football_nhl_actual_rehearsal import rehearse
from football_nhl_lock_adapter import rehearse_nhl
from test_football_full_chain import Backend

# Frozen copy of actual NHL workflow for offline regression.
SOURCE = "name: NHL OddsPapi Collector\n\non:\n  workflow_dispatch:\n  schedule:\n    - cron: '0 19,21,23,1,3,5 * * *'\n      timezone: 'Europe/Helsinki'\n\npermissions:\n  contents: write\n\njobs:\n  collect:\n    runs-on: ubuntu-latest\n\n    steps:\n      - uses: actions/checkout@v4\n\n      - uses: actions/setup-python@v5\n        with:\n          python-version: '3.12'\n\n      - name: Install dependencies\n        run: pip install requests\n\n      - name: Collect NHL data\n        env:\n          ODDSPAPI_API_KEY: ${{ secrets.ODDSPAPI_API_KEY }}\n        run: |\n          python <<'PY'\n          import os\n          import json\n          import requests\n          from pathlib import Path\n          from datetime import datetime, timezone\n          from time import monotonic_ns\n          from zoneinfo import ZoneInfo\n\n          now = datetime.now(ZoneInfo(\"Europe/Helsinki\"))\n          run_id = os.environ[\"GITHUB_RUN_ID\"]\n          run_attempt = os.environ[\"GITHUB_RUN_ATTEMPT\"]\n          stamp = (\n              now.strftime(\"%Y%m%d_%H%M%S\")\n              + f\"_{run_id}_{run_attempt}\"\n          )\n          folder = Path(\"data\")\n          folder.mkdir(exist_ok=True)\n\n          report = {\n              \"timestamp\": now.isoformat(),\n              \"request_started_utc\": None,\n              \"response_received_utc\": None,\n              \"request_duration_ms\": None,\n              \"tournamentId\": 234,\n              \"bookmaker\": \"unibet\",\n              \"required_markets\": [153, 1526, 1530],\n              \"success\": False\n          }\n\n          try:\n              key = os.environ.get(\"ODDSPAPI_API_KEY\")\n              if not key:\n                  raise RuntimeError(\"CREDENTIAL_MISSING\")\n\n              report[\"request_started_utc\"] = datetime.now(timezone.utc).isoformat()\n              started_ns = monotonic_ns()\n\n              response = requests.get(\n                  \"https://api.oddspapi.io/v4/odds-by-tournaments\",\n                  params={\n                      \"apiKey\": key,\n                      \"tournamentIds\": 234,\n                      \"bookmaker\": \"unibet\",\n                      \"language\": \"en\",\n                      \"verbosity\": 3\n                  },\n                  timeout=90\n              )\n\n              report[\"response_received_utc\"] = datetime.now(timezone.utc).isoformat()\n              report[\"request_duration_ms\"] = round(\n                  (monotonic_ns() - started_ns) / 1_000_000, 3\n              )\n              report[\"http_status\"] = response.status_code\n\n              if response.status_code == 200:\n                  data = response.json()\n                  path = folder / f\"NHL_raw_{stamp}.json\"\n                  path.write_text(\n                      json.dumps(data, ensure_ascii=False),\n                      encoding=\"utf-8\"\n                  )\n                  json.loads(path.read_text(encoding=\"utf-8\"))\n                  report[\"raw_file\"] = str(path)\n                  report[\"bytes\"] = path.stat().st_size\n                  report[\"success\"] = True\n              else:\n                  report[\"error\"] = f\"HTTP_{response.status_code}\"\n\n          except Exception as exc:\n              report[\"error\"] = type(exc).__name__\n\n          finally:\n              path = folder / f\"NHL_report_{stamp}.json\"\n              path.write_text(\n                  json.dumps(report, indent=2),\n                  encoding=\"utf-8\"\n              )\n              print(json.dumps(report, indent=2))\n          PY\n\n      - name: Save research data\n        run: |\n          git config user.name \"NHL Collector\"\n          git config user.email \"collector@users.noreply.github.com\"\n\n          git add data/\n\n          if git diff --cached --quiet; then\n            echo \"NO_NEW_DATA\"\n            exit 0\n          fi\n\n          git commit -m \"NHL collection\"\n\n          for attempt in 1 2 3; do\n            echo \"Save attempt $attempt\"\n\n            if git pull --rebase origin main; then\n              if git push origin HEAD:main; then\n                echo \"NHL_DATA_SAVED\"\n                exit 0\n              fi\n            else\n              git rebase --abort || true\n              exit 1\n            fi\n\n            sleep $((attempt * 10))\n          done\n\n          echo \"NHL_SAVE_FAILED\"\n          exit 1\n      - name: Backup failed collection\n        if: failure() && !cancelled()\n        uses: actions/upload-artifact@v4\n        with:\n          name: nhl-odds-backup-${{ github.run_id }}-${{ github.run_attempt }}\n          path: |\n            data/NHL_raw_*_${{ github.run_id }}_${{ github.run_attempt }}.json\n            data/NHL_report_*_${{ github.run_id }}_${{ github.run_attempt }}.json\n          retention-days: 30\n          if-no-files-found: warn\n"

class ActualNHLTests(unittest.TestCase):
    def test_success_and_http_failure(self):
        for status in (200,429):
            with self.subTest(status=status), tempfile.TemporaryDirectory() as d:
                response=Mock(status_code=status)
                response.json.return_value=[{"fixtureId":"synthetic"}]
                b=Backend()
                def collect():
                    self.assertEqual(b.state["owner"],"nhl")
                    report=rehearse(SOURCE,d,response)
                    self.assertEqual(report["http_status"],status)
                    self.assertEqual(report["success"],status==200)
                    self.assertEqual(len(list(Path(d).glob("data/NHL_raw_*.json"))),int(status==200))
                    return report["success"]
                persist=Mock(return_value=True)
                with patch("builtins.print"):
                    result=rehearse_nhl(b,"nhl",collect,persist)
                if status==200:
                    self.assertEqual(result,(True,"completed"))
                    persist.assert_called_once()
                    self.assertIsNone(b.state["owner"])
                else:
                    self.assertEqual(result,(False,"work_failed_lock_retained"))
                    persist.assert_called_once()
                    self.assertEqual(b.state["owner"],"nhl")
