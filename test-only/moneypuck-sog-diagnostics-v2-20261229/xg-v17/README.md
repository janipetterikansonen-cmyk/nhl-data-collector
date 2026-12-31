# MoneyPuck v17 — closed-batch provenance preflight, TEST_ONLY

This is a new observer-only proposal in the separate diagnostics branch. The approved collection package, runtime, scheduler, frozen cohort, ledger, source/archive data, production models and acceptance rules are unchanged. No source requests or OddsPapi credits. No changes even to v16. Do not copy prospective raw artifacts into Git.

## Actual state 31 December 2026

The current Library ledger was read again: libfile_786f9f22815c8191aedd02cafe57a3aa, v1, backing file_0000000016b492108c9322e55195044c. Exact previously materialized bytes SHA ea0ee811fee7d4883bc7f893b0cadf13af12a17204a976016221974566bfb465 match that version. One ACTIVATE event, 0 attempted / 0 closed / 0 diagnosed, no pending. No new primary evidence and no prospective validation. Preflight PASS means the empty ledger is internally consistent, NOT that the collection or xG correction succeeded.

## Gap identified in v16

v16 validates a readback SHA's length, but does not check it against the exact earlier ledger state. A syntactically valid wrong SHA could pass its reservation envelope test. It also checks per-game result equality only for complete primary evidence, not all existing HOLD results. These are weaknesses of the **observer prototype**, not demonstrated defects in actual collected data or in the production pipeline. The frozen carrier already verifies the Library CAS readback at capture time. No modification of that carrier is proposed.

## Added offline evidence checks

- Anchor the immutable ACTIVATE v1 bytes against their independently recorded SHA. The approved ledger serializer writes UTF-8 JSON (indent=2, ensure_ascii=False, allow_nan=False, newline). Reconstruct the ledger prefix through each RESERVATION and compare its exact SHA and event-count version to the artifact readback. The approved carrier appends one event per version; v0 was empty.
- Verify strictly pinned current ledger bytes, event count/version, chain via original ledger.py, chronological events, artifact identity non-reuse and distinct file/bundle hashes. Snapshot input files once into private temp storage, then use unchanged v16 on those snapshots.
- Check artifact SHA, ZIP CRC, member/manifest uniqueness and exact contents before interpreting any outcome. Reject duplicate JSON keys or nonfinite constants in control JSON.
- Require reservation, cohort, outcome and close identities to agree; ensure outcome timestamps lie between reservation and close. Existing result JSON must equal its outcome row for all statuses, including HOLD. No result file is expected for a missed fixture or pre-capture window expiry per capture_reserved.py.
- Detect extra source/result IDs, missing receipts, wrong receipt source IDs, inconsistent chronology, successful receipts with no bytes and unmatched raw byte SHA/length.
- Do not turn a HOLD into a pass. The original v16 event diagnosis is called only after preflight. Output includes reservation prefix checks and explicitly false primary_validation_complete; no new accepted or corrected xG.

## Limitations

This is not a trusted connector or a scheduler run. The operator must independently obtain the **latest** ledger version, expected SHA and exact backing artifacts from Library. The prior reservation readback backing file ID is only checked syntactically; the observer cannot independently authenticate that historical Library ID, scheduler identity, or a wholly forged future ledger supplied with a self-asserted hash. Reconstruction assumes the pinned carrier's one-event-per-version and unchanged exact serialization; deviations stop the observer for review, not a production rejection or altered approval rule. The observer imposes bounded private working limits (550 MB per ZIP, 200 entries, 4.2 GB expanded); a larger valid bundle requires separate offline review and does not change collector status.

## Tests

32 v17 checks, including positive synthetic closed HOLD and pending cases; corrupt manifests, duplicate members, wrong hashes, versions and reservations, missing/mismatched results and receipts, and invalid chronology. Mock reservations/outcomes were created only in temporary test directories. One historical 2026020614 raw-payload transport test uses fabricated test timestamps and reservation envelope explicitly outside the 63 cohort. v16 regression suite separately replayed historical 41/41 diagnostic results against v14. No real new fixtures, no actual source fetch, no production xG correction. See test outputs.

## Reproduction

Use the approved package and independently pinned v1 ledger already described in v16. Supply all exact closed bundles using repeated --bundle (currently none).
```sh
python verified_observer.py --package /path/to/approved.zip --ledger /path/to/pinned-ledger.json --ledger-sha ea0ee811fee7d4883bc7f893b0cadf13af12a17204a976016221974566bfb465 --ledger-version 1 --out /tmp/observer_TEST_ONLY.json
```
For a later genuine ledger, replace version/SHA with independently retrieved current values. Missing or contradictory evidence stops before writing a report. Unit tests use the documented workspace layout (v16 and inputs/v16, inputs/v13-fresh). Tests and report are observational only, not part of the approved runtime.

Next: first genuine closed Library artifact from the existing scheduled varjo-63 collection, if it succeeds. Run the observer read-only, no retry of the original source capture.
