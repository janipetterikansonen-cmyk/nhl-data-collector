#!/usr/bin/env bash
# Capture the same eight byte streams used in the verified 2026-12-23 baseline.
set -euo pipefail
out=os-audit
mkdir "$out"
cat /etc/os-release > "$out/os-release"
printf '%s\n' "${ImageOS:-unknown}" "${ImageVersion:-unknown}" > "$out/runner-image"
uname -m > "$out/architecture"
dpkg-query -W -f='${Package}\t${Architecture}\t${Version}\n' | LC_ALL=C sort > "$out/dpkg.tsv"
python --version > "$out/python-version"
R --version > "$out/r-version"
for executable in python Rscript; do sha256sum "$(readlink -f "$(command -v "$executable")")"; done > "$out/runtime.sha256"
Rscript -e 'cat(extSoftVersion(),sep="\n"); print(sessionInfo())' > "$out/r-system"
(cd "$out" && sha256sum architecture dpkg.tsv os-release python-version r-system r-version runner-image runtime.sha256 > SHA256SUMS)
python scripts/verify_fastrhockey_os.py data/audit/fastrhockey-os-baseline-20261223.sha256 "$out" "$out/verification.json"
