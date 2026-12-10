"""Read active NHL workflow states; fail closed. Not a distributed lock."""
import requests

ACTIVE = ("queued", "in_progress", "waiting", "pending", "requested")

def nhl_state(repo, token, get=requests.get):
    if not repo or not token:
        return None, False
    try:
        # Query active states separately, so completed history cannot hide active runs.
        for status in ACTIVE:
            response = get(
                f"https://api.github.com/repos/{repo}/actions/workflows/nhl-collector.yml/runs",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
                params={"per_page": 100, "status": status}, timeout=15, allow_redirects=False)
            if response.status_code != 200:
                return None, False
            data = response.json()
            runs, total = data["workflow_runs"], data["total_count"]
            if not isinstance(runs, list) or type(total) is not int or total < 0:
                return None, False
            if total > 0 and runs and all(r["status"] == status for r in runs):
                return True, True
            if total != 0 or runs:
                return None, False
        return False, True
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return None, False
