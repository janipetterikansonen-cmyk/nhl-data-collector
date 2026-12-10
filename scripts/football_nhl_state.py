"""Read NHL workflow state; fail closed. Snapshot is not a distributed lock."""
import requests

def nhl_state(repo, token, get=requests.get):
    if not repo or not token:
        return None, False
    try:
        response = get(
            f"https://api.github.com/repos/{repo}/actions/workflows/nhl-collector.yml/runs",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
            params={"per_page": 100}, timeout=15, allow_redirects=False)
        if response.status_code != 200:
            return None, False
        data = response.json()
        runs = data["workflow_runs"]
        if not isinstance(runs, list) or not runs or type(data["total_count"]) is not int:
            return None, False
        # A truncated history cannot establish absence of older active runs.
        if data["total_count"] > len(runs):
            return None, False
        for run in runs:
            if run["status"] != "completed":
                return True, True
        return False, True
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return None, False
