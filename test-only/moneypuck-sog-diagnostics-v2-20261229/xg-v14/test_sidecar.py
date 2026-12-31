import copy,json,tempfile,unittest
from sidecar import *
def d(**kw):
    r=dict(all_official_full_sog_agree=True,complete_reg_exact_unblocked_mapping=True,shadow_reg_sog_matches=True,label_only_structural_candidate=True,exposure_counts={'exact_shot_miss_conflict':1})
    r.update(kw);return r
def m():return dict(pairs=[],unmatched_left=[],unmatched_right=[])
class Tests(unittest.TestCase):
 def test_label_only(self):self.assertEqual(route(d(),m(),[],[])[0],'HOLD_STRUCTURAL_LABEL_SHADOW_ONLY')
 def test_endpoint_priority(self):self.assertEqual(route(d(all_official_full_sog_agree=False,complete_reg_exact_unblocked_mapping=False),m(),[],[])[0],'HOLD_OFFICIAL_SOURCE_CONFLICT')
 def test_coverage_priority(self):self.assertEqual(route(d(complete_reg_exact_unblocked_mapping=False),m(),[],[])[0],'HOLD_EVENT_COVERAGE')
 def test_unresolved_sog(self):self.assertEqual(route(d(shadow_reg_sog_matches=False),m(),[],[])[0],'HOLD_EVENT_COVERAGE')
 def test_clean_stays_hold(self):self.assertEqual(route(d(exposure_counts={}),m(),[],[])[0],'HOLD_NO_DISCREPANCY_OBSERVED')
 def test_ot_separate(self):
    a=m();a['unmatched_right']=[dict(period=4,event='SHOT')]
    c,f=route(d(exposure_counts={}),a,[],[]);self.assertEqual(c,'HOLD_OTHER_DIAGNOSTIC_DIFFERENCE');self.assertIn('OT_EVENT_DIFFERENCE',f)
 def test_feature_gap(self):
    c,f=route(d(exposure_counts={'shot_type_gap':1,'verified_previous_event_conflict':1}),m(),[],[]);self.assertEqual(c,'HOLD_OTHER_DIAGNOSTIC_DIFFERENCE');self.assertEqual(set(f),{'SHOT_TYPE_EVIDENCE_GAP','PREDECESSOR_FEATURE_DIFFERENCE'})
 def test_archive_sha(self):
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/'fake.zip';p.write_bytes(b'wrong')
        with self.assertRaisesRegex(ValueError,'FRESH_ARCHIVE_SHA'):unpack_new(p,Path(t))
 def test_duplicate_history(self):
    x=dict(records=[dict(nhl_game_id=1,status='verified')]*2,counts={'verified':2})
    with self.assertRaisesRegex(ValueError,'DUPLICATE_HISTORICAL_GAME'):read_records(x)
 def test_output_guard(self):
    with tempfile.TemporaryDirectory() as t:
        p=Path(t);(p/'data').mkdir()
        for x in (p/'production.json',p/'data'/'proposal_TEST_ONLY.json'):
            with self.assertRaisesRegex(ValueError,'OUTPUT_NOT_TEST_ONLY'):write_new(x,{})
        x=p/'proposal_TEST_ONLY.json';write_new(x,{'a':1})
        with self.assertRaises(FileExistsError):write_new(x,{'a':2})
        self.assertEqual(json.loads(x.read_text()),{'a':1})
 def test_actual_contract(self):
    r=json.loads((HERE/'diagnostics_TEST_ONLY.json').read_text());self.assertEqual(r['schema'],SCHEMA);self.assertFalse(r['production_ingestion_allowed']);self.assertNotIn('records',r)
    self.assertEqual(r['diagnostic_route_counts'],{'original_rejected':{'HOLD_EVENT_COVERAGE':19,'HOLD_STRUCTURAL_LABEL_SHADOW_ONLY':9,'HOLD_OFFICIAL_SOURCE_CONFLICT':6},'recent_verified_control':{'HOLD_NO_DISCREPANCY_OBSERVED':5,'HOLD_EVENT_COVERAGE':2}})
    self.assertEqual(len(r['items']),41);self.assertEqual(len({x['game'] for x in r['items']}),41)
    self.assertEqual(Counter(x['historical_archive']['archived_status'] for x in r['items']),{'rejected':34,'verified':7})
    for x in r['items']:
        a=copy.deepcopy(x);h=a.pop('diagnostic_sha256');self.assertEqual(h,sha(canonical(a)))
        self.assertIsNone(x['xg_for_production']);self.assertFalse(x['eligible_for_production']);self.assertFalse(x['auto_accept']);self.assertTrue(x['production_gate_unchanged'])
        self.assertNotIn('status',x);self.assertNotIn('xg_home_60',x);self.assertNotIn('xg_away_60',x)
    self.assertEqual(r['new_accepted'],0);self.assertEqual(r['odds_papi_credits'],0)
 def test_controls_preserved(self):
    r=json.loads((HERE/'diagnostics_TEST_ONLY.json').read_text());d={x['game']:x for x in r['items']}
    for g in (2026020613,2026020614):
        self.assertEqual(d[g]['historical_archive']['archived_status'],'verified');self.assertEqual(d[g]['diagnostic_route'],'HOLD_EVENT_COVERAGE')
if __name__=='__main__':unittest.main(verbosity=2)
