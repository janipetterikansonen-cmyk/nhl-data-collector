"""Offline execution of the actual NHL workflow collection block."""
import ast
from pathlib import Path
from unittest.mock import patch
import os
import requests

def extract(source):
    start = source.index("          python <<'PY'\n") + len("          python <<'PY'\n")
    end = source.index("\n          PY", start)
    code = "\n".join(line[10:] for line in source[start:end].splitlines())
    ast.parse(code)
    return code

def rehearse(source, directory, response):
    code = extract(source)
    previous = Path.cwd()
    try:
        os.chdir(directory)
        with patch.dict(os.environ, {"ODDSPAPI_API_KEY":"synthetic","GITHUB_RUN_ID":"1","GITHUB_RUN_ATTEMPT":"1"}), patch.object(requests,"get",return_value=response) as get:
            exec(compile(code,"nhl-workflow-offline","exec"),{})
            if get.call_count != 1:
                raise RuntimeError("unexpected_request_count")
        import json
        reports = list(Path("data").glob("NHL_report_*.json"))
        if len(reports) != 1:
            raise RuntimeError("missing_or_duplicate_report")
        report = json.loads(reports[0].read_text())
        return report
    finally:
        os.chdir(previous)
