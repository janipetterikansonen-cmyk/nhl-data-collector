"""Disabled by default; candidate for review, not scheduled."""
import json,os,uuid,re,subprocess
from pathlib import Path
from football_nhl_production_pipeline import run_nhl
from football_nhl_production_storage import persist_nhl

COLLECTOR = "import os\nimport json\nimport requests\nfrom pathlib import Path\nfrom datetime import datetime, timezone\nfrom time import monotonic_ns\nfrom zoneinfo import ZoneInfo\n\nnow = datetime.now(ZoneInfo(\"Europe/Helsinki\"))\nrun_id = os.environ[\"GITHUB_RUN_ID\"]\nrun_attempt = os.environ[\"GITHUB_RUN_ATTEMPT\"]\nstamp = (\n    now.strftime(\"%Y%m%d_%H%M%S\")\n    + f\"_{run_id}_{run_attempt}\"\n)\nfolder = Path(\"data\")\nfolder.mkdir(exist_ok=True)\n\nreport = {\n    \"timestamp\": now.isoformat(),\n    \"request_started_utc\": None,\n    \"response_received_utc\": None,\n    \"request_duration_ms\": None,\n    \"tournamentId\": 234,\n    \"bookmaker\": \"unibet\",\n    \"required_markets\": [153, 1526, 1530],\n    \"success\": False\n}\n\ntry:\n    key = os.environ.get(\"ODDSPAPI_API_KEY\")\n    if not key:\n        raise RuntimeError(\"CREDENTIAL_MISSING\")\n\n    report[\"request_started_utc\"] = datetime.now(timezone.utc).isoformat()\n    started_ns = monotonic_ns()\n\n    response = requests.get(\n        \"https://api.oddspapi.io/v4/odds-by-tournaments\",\n        params={\n            \"apiKey\": key,\n            \"tournamentIds\": 234,\n            \"bookmaker\": \"unibet\",\n            \"language\": \"en\",\n            \"verbosity\": 3\n        },\n        timeout=90\n    )\n\n    report[\"response_received_utc\"] = datetime.now(timezone.utc).isoformat()\n    report[\"request_duration_ms\"] = round(\n        (monotonic_ns() - started_ns) / 1_000_000, 3\n    )\n    report[\"http_status\"] = response.status_code\n\n    if response.status_code == 200:\n        data = response.json()\n        path = folder / f\"NHL_raw_{stamp}.json\"\n        path.write_text(\n            json.dumps(data, ensure_ascii=False),\n            encoding=\"utf-8\"\n        )\n        json.loads(path.read_text(encoding=\"utf-8\"))\n        report[\"raw_file\"] = str(path)\n        report[\"bytes\"] = path.stat().st_size\n        report[\"success\"] = True\n    else:\n        report[\"error\"] = f\"HTTP_{response.status_code}\"\n\nexcept Exception as exc:\n    report[\"error\"] = type(exc).__name__\n\nfinally:\n    path = folder / f\"NHL_report_{stamp}.json\"\n    path.write_text(\n        json.dumps(report, indent=2),\n        encoding=\"utf-8\"\n    )\n    print(json.dumps(report, indent=2))"

def run(directory,identity,recovery_destination,approved=False):
    if approved is not True:
        return False,"production_disabled"
    root=Path(directory).resolve()
    if root!=Path.cwd().resolve():
        raise ValueError("wrong_working_directory")
    run_id,attempt,job,nonce=identity
    if not all(re.fullmatch(r"[0-9]+",v) for v in (run_id,attempt)):
        raise ValueError("invalid_identity")
    if (os.environ.get("GITHUB_RUN_ID"),os.environ.get("GITHUB_RUN_ATTEMPT"))!=(run_id,attempt):
        raise ValueError("environment_identity_mismatch")
    def git(*args):
        return subprocess.check_output(["git",*args],cwd=root,text=True).strip()
    def verify_checkout():
        if git("symbolic-ref","HEAD")!="refs/heads/main":
            raise RuntimeError("wrong_branch_before_request")
        git("fetch","origin","refs/heads/main")
        if git("rev-parse","HEAD")!=git("rev-parse","FETCH_HEAD"):
            raise RuntimeError("stale_main_before_request")
        if git("status","--porcelain"):
            raise RuntimeError("dirty_checkout_before_request")
    verify_checkout()
    def files():
        return sorted(str(p.relative_to(root)) for p in (root/"data").glob(f"NHL_*_{run_id}_{attempt}.json"))
    def collect():
        verify_checkout()
        if files():
            raise RuntimeError("run_files_already_exist")
        exec(compile(COLLECTOR,"nhl-collector","exec"),{})
        reports=[p for p in files() if p.startswith("data/NHL_report_")]
        if len(reports)!=1:
            raise RuntimeError("missing_or_duplicate_report")
        return json.loads((root/reports[0]).read_text())["success"] is True
    def persist():
        return persist_nhl(root,files(),run_id,attempt,True,target_branch="main")
    return run_nhl(root,identity,collect,persist,True,recovery_destination=recovery_destination)
