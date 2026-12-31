import json,unittest,tempfile
from compat import *
class Tests(unittest.TestCase):
 def setUp(self):self.r=json.loads((HERE/'report.json').read_text())
 def test_pinned_workflows(self):
    self.assertEqual(sha((HERE/'collector_snapshot.yml').read_bytes()),COL);self.assertEqual(sha((HERE/'merge_snapshot.yml').read_bytes()),MER)
 def test_tampered_snapshot(self):
    with tempfile.TemporaryDirectory() as t:
        p=Path(t)/'bad.yml';p.write_text('bad')
        with self.assertRaisesRegex(ValueError,'WORKFLOW_SNAPSHOT_SHA'):extract(p,MER,'cat')
 def test_actual_collector_functions(self):
    n,h=collector();self.assertEqual(n['SEASON'],2026);self.assertTrue(callable(n['summarize']));self.assertNotIn('main',n);self.assertNotIn('requests',n);self.assertEqual(h,self.r['collector_python_sha256'])
 def test_both_merges_byte_identical(self):
    for x in self.r['runs'].values():
        self.assertTrue(x['byte_identical']);self.assertEqual(x['baseline'],x['sidecar']);self.assertTrue(x['baseline']['inputs_unchanged'])
 def test_fixture_counts(self):
    for x in self.r['runs'].values():
        q=x['baseline']['quality'];self.assertEqual((q['unique_fixtures'],q['odds_rows'],q['snapshots']),(41,287,41))
 def test_actual_original_status(self):
    x=self.r['runs']['historical_archive'];self.assertEqual(x['collector_archive_counts'],{'verified':161,'missing':0,'rejected':34});self.assertEqual(x['baseline']['quality']['xg_status'],{'verified':6,'rejected':35});self.assertTrue(x['collector_would_fail'])
 def test_actual_fresh_status(self):
    x=self.r['runs']['fresh_collector_offline'];self.assertEqual(x['collector_archive_counts'],{'verified':7,'rejected':34});self.assertEqual(x['baseline']['quality']['xg_status'],{'verified':7,'rejected':34});self.assertTrue(x['collector_would_fail'])
 def test_misplaced_sidecar(self):
    z=self.r['misplaced_sidecar'];self.assertNotEqual(z['returncode'],0);self.assertFalse(z['output_written']);self.assertTrue(z['inputs_unchanged']);self.assertTrue(z['missing_records_error'])
 def test_discrepancy_witness(self):
    self.assertEqual([x['game'] for x in self.r['fresh_gate_verified_with_diagnostic_difference']],[2026020554,2026020614]);self.assertTrue(all(x['diagnostic_route']=='HOLD_EVENT_COVERAGE' for x in self.r['fresh_gate_verified_with_diagnostic_difference']))
 def test_no_production_claim(self):
    self.assertTrue(self.r['synthetic_odds']);self.assertFalse(self.r['production_approved']);self.assertEqual(self.r['new_accepted'],0);self.assertEqual(self.r['odds_papi_credits'],0)
if __name__=='__main__':unittest.main(verbosity=2)
