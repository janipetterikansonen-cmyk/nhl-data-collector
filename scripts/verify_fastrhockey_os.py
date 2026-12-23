"""Validate the exact eight observed OS/runtime hashes. Never rebaseline."""
import hashlib
import json
import re
import sys
from pathlib import Path

NAMES = {
    "architecture", "dpkg.tsv", "os-release", "python-version",
    "r-system", "r-version", "runner-image", "runtime.sha256",
}
LINE = re.compile(r"([0-9a-f]{64})  ([a-z0-9.-]+)")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_regular(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{path.name}: not a regular file")
    return path.read_bytes()


def verify(baseline, observed):
    result = {"status": "HOLD", "checks": {}, "errors": []}
    try:
        raw = read_regular(baseline)
        result["baseline_sha256"] = digest(raw)
        expected = {}
        for line in raw.decode("ascii").splitlines():
            match = LINE.fullmatch(line)
            if not match or match[2] not in NAMES or match[2] in expected:
                raise ValueError("Malformed, unexpected or duplicate baseline entry")
            expected[match[2]] = match[1]
        if set(expected) != NAMES:
            raise ValueError("Baseline must contain exactly the eight required files")
    except (OSError, ValueError) as error:
        result["errors"].append(str(error))
        return result
    for name in sorted(NAMES):
        check = {"expected": expected[name], "observed": None, "match": False}
        try:
            check["observed"] = digest(read_regular(observed / name))
            check["match"] = check["observed"] == check["expected"]
        except (OSError, ValueError) as error:
            result["errors"].append(str(error))
        result["checks"][name] = check
    if all(c["match"] for c in result["checks"].values()) and not result["errors"]:
        result["status"] = "PASS"
    return result


def main():
    if len(sys.argv) != 4:
        print("usage: verify_fastrhockey_os.py BASELINE OBSERVED_DIR RECEIPT", file=sys.stderr)
        return 2
    baseline, observed, receipt = map(Path, sys.argv[1:])
    if receipt.resolve() == baseline.resolve() or receipt.exists():
        print("HOLD: receipt already exists or would replace baseline", file=sys.stderr)
        return 2
    r = verify(baseline, observed)
    receipt.write_text(json.dumps(r, indent=2, sort_keys=True) + "\n")
    for name, check in r["checks"].items():
        print(f"{name}: {'OK' if check['match'] else 'HOLD'}")
    for error in r["errors"]:
        print(f"HOLD: {error}")
    print(f"{r['status']}: {sum(c['match'] for c in r['checks'].values())}/8 OS/runtime checks")
    return 0 if r["status"] == "PASS" else 2


if __name__ == "__main__":
    sys.exit(main())
