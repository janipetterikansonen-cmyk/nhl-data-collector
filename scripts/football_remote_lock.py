"""Test-only remote lock. Never use against production ref."""
import requests

REF = "refs/heads/oddspapi-lock-test"

def acquire(repo, token, sha, post=requests.post):
    if not repo or not token or len(sha) != 40:
        return False
    try:
        r = post(f"https://api.github.com/repos/{repo}/git/refs",
                 headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
                 json={"ref": REF, "sha": sha}, timeout=15, allow_redirects=False)
        return r.status_code == 201 and r.json().get("ref") == REF and r.json().get("object", {}).get("sha") == sha
    except (requests.RequestException, ValueError, TypeError, AttributeError):
        return False

# Deliberately no automatic deletion: GitHub ref deletion has no
# documented compare-and-delete guarantee. Test cleanup is manual.
