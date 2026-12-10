"""Test-only Git backend. Uses non-force fast-forward updates."""
import json
import subprocess
from pathlib import Path

REF = "refs/heads/oddspapi-lock-state-test"

class GitBackend:
    def __init__(self, directory):
        self.directory = Path(directory)

    def git(self, *args, data=None):
        return subprocess.run(["git", *args], cwd=self.directory, input=data,
                              text=True, capture_output=True, check=True, timeout=30).stdout.strip()

    def read(self):
        self.git("fetch", "--no-tags", "origin", REF)
        version = self.git("rev-parse", "FETCH_HEAD")
        state = json.loads(self.git("show", version + ":lock-state.json"))
        return version, state

    def compare_and_set(self, version, proposed):
        blob = self.git("hash-object", "-w", "--stdin", data=json.dumps(proposed))
        tree = self.git("mktree", data=f"100644 blob {blob}\tlock-state.json\n")
        commit = self.git("commit-tree", tree, "-p", version, "-m", "Lock state transition")
        self.git("push", "origin", commit + ":" + REF)
        return True
