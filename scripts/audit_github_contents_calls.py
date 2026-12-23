"""Conservative source-level review gate for accidental raw GitHub API calls.

This is an advisory static check, not a sandbox or proof about dynamic code.
The five pre-existing reviewed raw callers are pinned to their Git blob IDs.
New or modified raw API callers require review instead of automatic approval.
"""
import hashlib
import pathlib
import re
import subprocess
import sys

SUFFIXES = {".py", ".r", ".sh", ".yaml", ".yml", ".js", ".ts", ".ps1",
            ".bash", ".zsh", ".rb", ".go", ".rs", ".php"}
SELF = {"scripts/audit_github_contents_calls.py",
        "scripts/test_audit_github_contents_calls.py"}
REVIEWED = {
    # These two files use the Contents API for readback only.
    ".github/workflows/nhl-maaliero22b-remote-test.yml": "25875d614c2527e8df42ad5349e9a96378d779e2",
    "nhl_maaliero22b_remote_verify.py": "8f18deb88aa9fc6cc4b8a8e6fd507ffd57dbb5ea",
    # The previously tested safe writer and its isolated tests.
    "scripts/github_safe_contents.py": "c44d0a0b741d23b822744519f2f106ad280f0731",
    "scripts/test_github_safe_contents.py": "f7aa56f97d7c327a71cf00064b2678ff10bf59db",
    "scripts/test_github_safe_contents_live.py": "604efbee8f0e492f3cfee847edf25eb60597bfe5",
}
RAW = re.compile(
    r"api\.github\.com|GITHUB_API_URL|/contents(?:/|\b)|"
    r"\bgh\s+api\b|['\"]gh['\"]\s*,\s*['\"]api['\"]|"
    r"\.(?:create_file|update_file|create_or_update_file|delete_file|get_contents)\s*\(|"
    r"\bgithub_(?:create_file|update_file|delete_file)\b|"
    r"(?-i:\bfrom\s+github\s+import\b|\bimport\s+github\b)",
    re.IGNORECASE,
)


def blob_id(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data,
                        usedforsecurity=False).hexdigest()


def covered(path):
    p = pathlib.PurePosixPath(path)
    return (not path.startswith("data/") and path not in SELF
            and (p.suffix.lower() in SUFFIXES
                 or p.parts[0] in {"scripts", ".github"}))


def check(path, data, reviewed=REVIEWED):
    if not covered(path):
        return []
    if path in reviewed:
        return [] if blob_id(data) == reviewed[path] else [
            (path, 0, "previously reviewed raw API caller changed; re-audit required")]
    try:
        source = data.decode("utf-8")
    except UnicodeDecodeError:
        return [(path, 0, "covered source is not UTF-8; review required")]
    return [(path, source.count("\n", 0, m.start()) + 1,
             "raw GitHub API marker requires reviewed protocol")
            for m in RAW.finditer(source)]


def main():
    root = pathlib.Path(subprocess.check_output(
        ["git", "rev-parse", "--show-toplevel"], text=True).strip())
    paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode().split("\0")
    scanned = 0
    findings = []
    for path in filter(None, paths):
        if not covered(path):
            continue
        scanned += 1
        file = root / path
        if file.is_symlink() or not file.is_file():
            findings.append((path, 0, "covered source not a regular file"))
            continue
        findings.extend(check(path, file.read_bytes()))
    # Removing a pinned writer/readback caller is also a review event.
    for path in REVIEWED:
        if path not in paths:
            findings.append((path, 0, "reviewed path removed; review required"))
    for path, line, reason in findings:
        print(f"HOLD {path}:{line}: {reason}")
    print(f"{'HOLD' if findings else 'PASS'}: {scanned} tracked source files; "
          f"{len(findings)} review findings")
    return 2 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
