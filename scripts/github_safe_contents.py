"""One-file, fail-closed GitHub Contents API writer.

Default is create-only. A change to existing bytes requires the blob SHA
captured BEFORE constructing the replacement. Never refresh it to force a
conflicting edit. A write is not successful until the branch is read back.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

LIMIT = 1024 * 1024  # Contents GET inline Base64 boundary
SHA = re.compile(r"[a-f0-9]{40}")
REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")


class Hold(RuntimeError):
    """Stop: do not retry the write or overwrite any observed remote bytes."""


class ApiFailure(Exception):
    def __init__(self, status: int | None):
        self.status = status
        super().__init__(f"HTTP {status}" if status is not None else "transport/response failure")


def git_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data,
                        usedforsecurity=False).hexdigest()


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class Snapshot:
    blob_sha: str
    data: bytes


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Do not forward the Authorization header to any redirect target.
        return None


class GitHub:
    def __init__(self, repo: str, branch: str, token: str,
                 transport=None):
        if not REPO.fullmatch(repo) or not branch or not token:
            raise ValueError("Explicit repository, branch and token required")
        self.base = "https://api.github.com/repos/" + repo
        self.branch = branch
        self.token = token
        self.transport = transport or self._http

    def _http(self, method, url, payload=None):
        req = urllib.request.Request(
            url, method=method,
            data=None if payload is None else json.dumps(payload).encode(),
            headers={
                "Authorization": "Bearer " + self.token,
                "Accept": "application/vnd.github+json",
                "Content-Type": "application/json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "nhl-research-safe-contents/1",
            })
        try:
            with urllib.request.build_opener(NoRedirect()).open(req, timeout=30) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            raise ApiFailure(error.code) from None
        except (OSError, ValueError):
            raise ApiFailure(None) from None

    def _url(self, path: str) -> str:
        if not path or any(p in ("", ".", "..") for p in path.split("/")) or "\\" in path:
            raise ValueError("Use a regular, normalized repository-relative path")
        return self.base + "/contents/" + urllib.parse.quote(path, safe="/")

    def read(self, path: str) -> Snapshot | None:
        url = self._url(path) + "?" + urllib.parse.urlencode({"ref": self.branch})
        try:
            status, body = self.transport("GET", url)
        except ApiFailure as error:
            if error.status != 404:
                raise Hold(f"Read failed ({error}); no write allowed") from None
            # A 404 alone could hide a missing branch/repository or permissions.
            ref = self.base + "/git/ref/heads/" + urllib.parse.quote(self.branch, safe="/")
            try:
                status, body = self.transport("GET", ref)
            except ApiFailure:
                raise Hold("404 cannot be classified: branch lookup failed") from None
            if (status != 200 or not isinstance(body, dict)
                    or body.get("ref") != "refs/heads/" + self.branch
                    or not isinstance(body.get("object"), dict)
                    or not SHA.fullmatch(str(body["object"].get("sha", "")))):
                raise Hold("404 cannot be classified: branch not verified")
            return None
        if status != 200 or not isinstance(body, dict):
            raise Hold("Unexpected contents response")
        if (body.get("type") != "file" or body.get("path") != path
                or body.get("encoding") != "base64"):
            raise Hold("Not a verifiable inline regular file")
        try:
            size = body["size"]
            if type(size) is not int or not 0 <= size <= LIMIT:
                raise ValueError("size")
            data = base64.b64decode("".join(body["content"].split()), validate=True)
            blob = body["sha"]
            if len(data) != size or blob != git_sha(data):
                raise ValueError("blob")
        except (KeyError, TypeError, ValueError, AttributeError):
            raise Hold("Invalid or unverifiable file bytes/blob SHA") from None
        return Snapshot(blob, data)

    def write(self, path: str, data: bytes, *, expected_sha: str | None = None,
              message: str = "Safely save verified research file") -> dict:
        if len(data) > LIMIT:
            raise Hold("File too large for independently verified Contents API readback")
        if expected_sha is not None and not SHA.fullmatch(expected_sha):
            raise ValueError("Expected SHA must be a 40-character Git blob SHA")
        before = self.read(path)
        desired = git_sha(data)
        if before is not None and before.data == data:
            return self._receipt("UNCHANGED", before, desired)
        if before is None:
            if expected_sha is not None:
                raise Hold("Expected file is missing; will not recreate it")
        elif expected_sha != before.blob_sha:
            raise Hold("Existing bytes differ or expected SHA is stale; no write allowed")

        payload = {"message": message, "branch": self.branch,
                   "content": base64.b64encode(data).decode("ascii")}
        if before is not None:
            # The SHA from the *validated* read equals the pre-edit expectation.
            payload["sha"] = before.blob_sha

        try:
            status, result = self.transport("PUT", self._url(path), payload)
        except ApiFailure as error:
            # Even a timeout can follow a committed write. Never issue another PUT.
            after = self.read(path)
            if after is not None and after.data == data:
                return self._receipt("VERIFIED_AFTER_WRITE_ERROR", after, desired,
                                     write_status=error.status)
            raise Hold(f"Write failed ({error}); requested bytes not verified; no retry") from None

        # Inspect the response as well as an independent branch read.
        after = self.read(path)
        if after is None or after.data != data or after.blob_sha != desired:
            raise Hold("Readback mismatch; no second write or rollback")
        reported = result.get("content") if isinstance(result, dict) else None
        reported_sha = reported.get("sha") if isinstance(reported, dict) else None
        expected_status = 201 if before is None else 200
        if status != expected_status or reported_sha != desired:
            raise Hold("Write response inconsistent despite matching readback; review required")
        return self._receipt("CREATED" if before is None else "UPDATED", after,
                             desired, write_status=status)

    def _receipt(self, outcome, snapshot, desired, **extra):
        if snapshot.blob_sha != desired:
            raise Hold("Readback Git blob SHA mismatch")
        return {"outcome": outcome, "branch": self.branch,
                "blob_sha": snapshot.blob_sha, "sha256": sha256(snapshot.data), **extra}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--branch", required=True)
    parser.add_argument("--path", required=True)
    parser.add_argument("--file", required=True)
    parser.add_argument("--expected-sha")
    parser.add_argument("--message", required=True)
    args = parser.parse_args()
    try:
        from pathlib import Path
        client = GitHub(args.repo, args.branch, os.environ["GITHUB_TOKEN"])
        receipt = client.write(args.path, Path(args.file).read_bytes(),
                               expected_sha=args.expected_sha, message=args.message)
        print(json.dumps({"path": args.path, **receipt}, sort_keys=True))
    except (Hold, ValueError, KeyError, OSError) as exc:
        # Never print token or request body.
        print(f"HOLD: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
