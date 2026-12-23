"""GitHub Actions live test. Only synthetic TEST_ONLY data, only audit branch."""
import json
import os

from github_safe_contents import GitHub, Hold, git_sha, sha256

BRANCH = "audit/moneypuck-sog-20261216"
REPO = "janipetterikansonen-cmyk/nhl-data-collector"


def require(condition, label):
    if not condition:
        raise RuntimeError(label)
    print("PASS:", label, flush=True)


def must_hold(action, label):
    try:
        action()
    except Hold:
        print("PASS:", label, flush=True)
    else:
        raise RuntimeError("Expected HOLD: " + label)


def main():
    if os.environ.get("GITHUB_REF") != "refs/heads/" + BRANCH or os.environ.get("GITHUB_REPOSITORY") != REPO:
        raise RuntimeError("Canary is restricted to the named research branch/repository")
    run, attempt = os.environ["GITHUB_RUN_ID"], os.environ["GITHUB_RUN_ATTEMPT"]
    if not run.isdigit() or not attempt.isdigit():
        raise RuntimeError("Invalid run identity")
    path = f"data/audit/github-contents-TEST_ONLY/{run}-{attempt}.json"
    c = GitHub(REPO, BRANCH, os.environ["GITHUB_TOKEN"])
    first = b'{"type":"TEST_ONLY","version":1}\n'
    second = b'{"type":"TEST_ONLY","version":2}\n'
    other = b'{"type":"TEST_ONLY","version":3}\n'
    require(c.read(path) is None, "fresh isolated path")
    r = c.write(path, first, message="TEST_ONLY create safe contents canary")
    require(r["outcome"] == "CREATED" and r["sha256"] == sha256(first), "create plus SHA-256 readback")
    require(c.write(path, first)["outcome"] == "UNCHANGED", "identical replay without commit")
    must_hold(lambda: c.write(path, second), "existing file without explicit expected SHA blocked")
    r = c.write(path, second, expected_sha=git_sha(first),
                message="TEST_ONLY update safe contents canary")
    require(r["outcome"] == "UPDATED" and r["sha256"] == sha256(second), "update with original blob SHA")
    must_hold(lambda: c.write(path, first, expected_sha=git_sha(first)), "stale SHA blocked")
    require(c.read(path).data == second, "canary unchanged after rejection")

    # Actual overlapping writes to the synthetic file: another writer commits
    # after preflight but before the first writer's PUT. No production files used.
    concurrent = GitHub(REPO, BRANCH, os.environ["GITHUB_TOKEN"])
    real_transport = c.transport
    attempted = []
    def race(method, url, payload=None):
        if method == "PUT":
            attempted.append(payload["sha"])
            concurrent.write(path, other, expected_sha=git_sha(second),
                             message="TEST_ONLY concurrent update wins")
        return real_transport(method, url, payload)
    c.transport = race
    must_hold(lambda: c.write(path, first, expected_sha=git_sha(second)),
              "actual concurrent update rejected")
    require(attempted == [git_sha(second)], "no blind write retry")
    final = concurrent.read(path)
    require(final is not None and final.data == other and final.blob_sha == git_sha(other),
            "concurrent writer content preserved and read back")
    print(json.dumps({"result":"PASS","type":"TEST_ONLY","path":path,
                      "branch":BRANCH,"blob_sha":final.blob_sha,
                      "sha256":sha256(final.data)}, sort_keys=True))


if __name__ == "__main__":
    main()
