# TEST_ONLY: nightly source revision verification (2026-12-30)

MoneyPuck.com public shot file, downloaded 30 December 06:09 UTC,
last modified 03:29 UTC (SHA pinned in compare.py). The archived
29 December morning shot source is the baseline. The exact raw
afternoon run 52534458325 SHA remains unavailable; the available GitHub
artifact is a backup, not verified raw source bytes. Fresh NHL official
PBP/landing for all nine games are SHA-verified against acquisition receipts.

All 3,453 full source shot rows in the 34 rejected + 7 control games
are identical, including all 124 columns and row order. All nine fresh
NHL JSON payloads in both endpoints are semantically unchanged. The
13 classification conflicts, two predecessor-linked dependencies, eight
shot-type gaps, and two OT differences remain. No replacement xG exists.

Across 195 records, 188 are byte-content-equivalent as parsed rows;
six more (506 rows) change ONLY shotID; one newly present game (2026020625)
has 69 rows. Strict unique within-game event ID and physical identity are
required before ignoring shotID changes. The comparison does not imply
a globally persistent event ID, nor permit approximate matching. 194/195
baseline records unchanged. All 161 comparable verified pairs match the
archived target xG exactly; no new game is admitted by this test.

Public provider documentation describes previous event and shot type
as model inputs (https://www.moneypuck.com/about.htm). It does not expose
the exact internal model weights/preprocessing for this season. Do not
substitute a different xG model or estimate missing values. Class-only
relabeling is not an xG recalculation. All nine remain HOLD.

New independent TEST_ONLY source evidence (not a modification of any
existing archive): Library libfile_916e0d72619881919613e3e9c7164810,
SHA256 1b9efffa9b744103d12b9bd22dbbcaafac16b7fa99c2b7535f7f7adea02213b9.
Extract into a separate directory and run from the parent test directory:
```sh
python xg-v5/compare.py --archive /path/to/old_34_7.zip --latest /path/to/new/shots_2026.zip --projection run_projection.json --nhl /path/to/new --out /tmp/compare-v5.json
cmp /tmp/compare-v5.json xg-v5/report.json
python xg-v5/test_compare.py
```
All scripts are offline. No production, model, archival, gate, schedule
or OddsPapi changes. No acceptance or imputation.
