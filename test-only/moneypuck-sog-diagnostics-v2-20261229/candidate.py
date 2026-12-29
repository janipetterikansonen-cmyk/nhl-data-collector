"""TEST_ONLY sidecar. Production gate remains the original function, unaltered."""
from collections import Counter
import math
from baseline import summarize, team

MODE = "TEST_ONLY"

def legacy(rows, result):
    if not rows:
        return {"status": "missing"}
    try:
        return {"status": "verified", **summarize(rows, result)}
    except (ValueError, KeyError, TypeError) as exc:
        return {"status": "rejected", "reason": str(exc)}

def sidecar(rows, result, detail, source_sha, expected_sha):
    """No mutation, no writes, no xG correction. Source mismatch is explicit."""
    result_id = result['nhl_game_id']
    d = result['official_payload']
    h, a = team(d['homeTeam']['abbrev']), team(d['awayTeam']['abbrev'])
    expected = {h:d['homeTeam']['sog'],a:d['awayTeam']['sog']}
    codes = set()
    if source_sha != expected_sha:
        codes.add("SOURCE_VERSION_MISMATCH")
    diagnostic = {
        "mode": MODE, "production_approved": False,
        "nhl_game_id": result_id, "source_sha256": source_sha,
        "target_source_sha256": expected_sha, "official_full_sog": expected,
        "candidate_correction_xg": None, "nhl_only_xg": None,
        "event_evidence": "UNAVAILABLE",
    }
    if not rows:
        codes.add("MP_ROWS_MISSING")
    if detail is None:
        codes.add("EVENT_EVIDENCE_UNAVAILABLE")
    else:
        if detail['game'] != result_id or set(detail['teams']) != {h,a}:
            raise ValueError("EVENT_EVIDENCE_IDENTITY_MISMATCH")
        # A second check binds event summary to the actual MP rows.
        full = Counter()
        reg = Counter()
        xg = {h:[],a:[]}
        for row in rows:
            p = int(row['period'])
            t = team(row['teamCode'])
            if p==5: continue
            if row['event'] in ('SHOT','GOAL'):
                full[t] += 1
                if p<=3: reg[t] += 1
            if p<=3: xg[t].append(float(row['xGoal']))
        full = {t:full[t] for t in (h,a)}
        reg = {t:reg[t] for t in (h,a)}
        raw_xg = {t:round(math.fsum(xg[t]),8) for t in (h,a)}
        if full != detail['full_mp_sog'] or reg != detail['reg_mp_sog'] or raw_xg != detail['mp_xg60']:
            raise ValueError("EVENT_EVIDENCE_MP_BINDING_MISMATCH")
        pbp, landing = detail['full_pbp_sog'], detail['full_landing_sog']
        if full != expected: codes.add("OFFICIAL_SOG_MISMATCH")
        if full != pbp: codes.add("SOG_PBP_MISMATCH")
        if pbp != landing: codes.add("NHL_SUMMARY_DIVERGENCE")
        if expected != landing: codes.add("NHL_SOURCE_SNAPSHOT_DIVERGENCE")
        if not detail['goal_match']: codes.add("REG_GOAL_MISMATCH")
        for key, code in [('class_diff','EVENT_CLASS_MISMATCH'), ('mp_only','MP_ONLY'),
                          ('nhl_only','NHL_ONLY'),('ambiguous','AMBIGUOUS_EVENT'),
                          ('block_base_candidates','BLOCK_CANDIDATE'),('block_exact_candidates','BLOCK_CANDIDATE'),
                          ('time_candidates','TIME_CANDIDATE'),('shooter_candidates','SHOOTER_CANDIDATE'),
                          ('coordinate_candidates','COORDINATE_CANDIDATE')]:
            if detail[key]: codes.add(code)
        events = [pair[0] for pair in detail['class_diff']] + detail['mp_only']
        if len({e['shotID'] for e in events})!=len(events):
            raise ValueError("DUPLICATE_RISK_EVENT")
        if any(not math.isfinite(e['xg']) or not 0<=e['xg']<=1 for e in events):
            raise ValueError("INVALID_RISK_XG")
        diagnostic.update(event_evidence="ARCHIVED_DIAGNOSTIC", mp_full_sog=full,
            mp_reg_sog=reg, nhl_pbp_full_sog=pbp, nhl_landing_full_sog=landing,
            sog_delta_vs_official={t:full[t]-expected[t] for t in (h,a)},
            raw_mp_xg60_diagnostic=raw_xg,
            mp_risk_xg={t:round(math.fsum(e['xg'] for e in events if e['team']==t),8) for t in (h,a)},
            class_diff_count=len(detail['class_diff']), mp_only_count=len(detail['mp_only']),
            nhl_only_count=len(detail['nhl_only']))
    diagnostic["reason_codes"] = sorted(codes)
    return diagnostic

def evaluate(rows,result,detail,source_sha,expected_sha):
    # The original gate controls the record, never the diagnostic sidecar.
    original=legacy(rows,result)
    try:
        diag=sidecar(rows,result,detail,source_sha,expected_sha)
    except (ValueError,KeyError,TypeError,OverflowError) as exc:
        diag={"mode":MODE,"production_approved":False,"nhl_game_id":result['nhl_game_id'],
              "reason_codes":["DIAGNOSTIC_ERROR"],"error":str(exc),"candidate_correction_xg":None}
    return {"legacy_record":original,"diagnostic":diag}
