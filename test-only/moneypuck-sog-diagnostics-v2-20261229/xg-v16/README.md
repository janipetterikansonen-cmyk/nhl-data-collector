# MoneyPuck v16 — prospective 63-game read-only observer (TEST_ONLY)

## Actual prospective status as of 31 December 2026
Read the exact Library ledger v1 (libfile_786f9f22815c8191aedd02cafe57a3aa, backing file_0000000016b492108c9322e55195044c); SHA ea0ee811fee7d4883bc7f893b0cadf13af12a17204a976016221974566bfb465. Its ACTIVATE head is 7e80c9b1e158943366546bdc16439d1b5dc236665f796169cf88f303878629a7. The actual first scheduler run reported HOLD due to unavailable tool interfaces; **0 attempted, 0 closed, 0 diagnosed, 0/63 prospective validation**. No exact cause beyond that interface-level report established. See Library MoneyPuck_varjo63_rajapintojen_varmennus_2026-12-31.md (libfile_667e3faccd108191ae7f3a4cb5151473). The approved collection schedule and runtime are not changed here.

## Technical proposal
The standalone observer consumes an independently pinned local ledger and all exact closed artifacts. No source requests, no reservations, no scheduling, no ledger writes, no changes to approval criteria. Pin and CRC-check the approved runtime ZIP; verify its runtime manifest, frozen cohort, ledger chain, activation binding, closed artifact set and SHA, reservation/readback binding and frozen outcome. Replay the frozen raw gate exactly for complete primary evidence; require replay and per-game result equality. Verify the source receipt identity, HTTP/bytes/SHA and common reservation/game deadline before v14 classification. Preserve raw-gate status in a distinct informational field; no production status or xG output fields. Only diagnose complete closed evidence; incomplete sources are HOLD and pending remains pending. Missing/extra artifacts fail closed. No replacements, retry, new acceptance or recalculation.

No authentic new source bytes were available from the prospective cohort. This is a separate Git diagnostics development proposal (not part of the approved collection runtime), not a change to the 63-game collection contract. The exact Library artifact identities and fresh ledger SHA must be obtained independently and materialized from Library before running; the tool validates bytes against these pins but does not itself authenticate Library IDs or scheduler execution. The operator is responsible for retrieving current authoritative state, not supplying self-asserted or stale hashes. Output is a new local TEST_ONLY file only. Do not copy prospective raw artifacts into Git. No automatic integration or production use.

## Offline checks
- Current actual ledger: empty report, WAIT_FOR_PRIMARY_EVIDENCE (not success/zero-discrepancy).
- Synthetic closed HOLD and pending cases: five mock reservations/HOLD rows, zero real reservations, no network; missing, unlisted, wrong-SHA and wrong-binding evidence rejected.
- Complete batch unit test: historical source bytes (2026020614) with explicitly synthetic reservation/timestamps for transport only, outside frozen cohort. This does not authenticate or simulate a real prospective capture.
- Historical evidence 41/41 diagnostic routes, reason codes, unresolved IDs, xG exposure and counts equal v14. Not independent validation.
- Source receipts wrong SHA/URL/outside window rejected; output seals and no auto-accept checked.

## Reproduction
Use original approved ZIP (Library libfile_c619b9982abc8191aee6215cbba5ab41, SHA pinned in code), pinned authoritative ledger and all closed bundles (none yet). From this directory:
```sh
python observe.py --package /path/to/approved.zip --ledger /path/to/pinned-ledger.json --ledger-sha <verified-ledger-SHA> --out /tmp/observer_TEST_ONLY.json
```
For a later closed batch, supply each exact archive using repeated --bundle. Unit tests use the documented workspace layout (v14, inputs/v13-fresh, inputs/v16) and historical v13 evidence. The actual empty report can be reproduced with the pins above. No xG correction result exists here.
