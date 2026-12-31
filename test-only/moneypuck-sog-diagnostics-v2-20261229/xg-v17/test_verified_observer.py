"""Offline fault injection; real v1 ledger, mock reservations, mock closed packets."""
import copy,json,tempfile,unittest,zipfile,io
from pathlib import Path
from verified_observer import *
ROOT=HERE.parent
IN=ROOT/'inputs/v16'
PACKAGE=next(IN.glob('*.zip'))
LEDGER=IN/'MoneyPuck_varjo63_keruuloki.json'
class Tests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.p=Path(self.t.name)
        self.L,_=v16.runtime(PACKAGE,self.p)
        self.c=self.L.load_cohort(self.p/'cohort.json')
        self.original=json.loads(LEDGER.read_bytes())
        self.reserved,_=self.L.reserve(self.original,self.c,'SYNTHETIC_OFFLINE_V17_RUN',self.L.date('2026-12-31T12:15:00Z'))
        self.res=self.reserved['events'][-1]
        self.ph=sha(ledger_bytes(self.reserved))
        self.rows=[dict(game_id=g,status='HOLD_SOURCE_OR_PARSE',raw_pass=False,production_approved=False,detail='reservation or fixture window expired before capture') for g in self.res['body']['due_ids']]
        self.g=self.rows[0]['game_id']
        self.files={'reservation.json':self.res,'durable-readback.json':dict(byte_exact_readback=True,ledger_sha256=self.ph,library_file_id=LEDGER_ID,file_id='file_SYNTHETIC_RESERVE',version=2,reservation_sha256=self.res['sha256'],run_id=self.res['body']['run_id']),
                    'outcome.json':dict(scope='TEST_ONLY',cohort_sha256=COHORT,reservation_sha256=self.res['sha256'],production_approved=False,rows=self.rows,completed_utc='2026-12-31T12:16:00Z')}
    def archive(self,files=None,manifest_mutator=None,duplicate=False):
        data={k:(v if isinstance(v,bytes) else json.dumps(v,allow_nan=False).encode()) for k,v in (files if files is not None else self.files).items()}
        manifest=''.join(f'{sha(v)}  {k}\n' for k,v in data.items())
        if manifest_mutator:manifest=manifest_mutator(manifest)
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
            for n,b in data.items():z.writestr(n,b)
            z.writestr('SHA256SUMS',manifest)
            if duplicate:z.writestr('reservation.json',data['reservation.json'])
        return buf.getvalue()
    def close(self,b,files=None):
        rows=(files or self.files)['outcome.json']['rows']
        return dict(type='CLOSE',reservation_sha256=self.res['sha256'],at='2026-12-31T12:17:00Z',artifact=dict(library_file_id='libfile_SYNTHETIC_ARTIFACT',file_id='file_SYNTHETIC_ARTIFACT',sha256=sha(b)),rows=[{k:r[k] for k in ('game_id','status','raw_pass','production_approved')} for r in rows])
    def fail(self,mutator,pattern):
        f=copy.deepcopy(self.files);mutator(f);b=self.archive(f)
        with self.assertRaisesRegex(ValueError,pattern):batch_preflight(b,self.res,2,self.ph,self.close(b,f))
    def test_real_v1_empty(self):
        r=observe_verified(PACKAGE,LEDGER,ACTIVATED_V1,1,[])
        self.assertEqual((r['attempted'],r['closed'],r['diagnosed']),(0,0,0));self.assertFalse(r['primary_validation_complete']);self.assertEqual(r['validation_status'],'WAIT_FOR_PRIMARY_EVIDENCE')
    def test_valid_synthetic_close_end_to_end(self):
        b=self.archive();a=self.close(b);l=self.L.add(self.reserved,self.c,a)
        p=self.p/'closed.json';p.write_bytes(ledger_bytes(l));z=self.p/'batch.zip';z.write_bytes(b)
        r=observe_verified(PACKAGE,p,sha(p.read_bytes()),3,[z])
        self.assertEqual((r['closed'],r['diagnosed'],r['strict_pass']),(5,0,0));self.assertFalse(r['production_approved']);self.assertEqual(r['new_accepted'],0);self.assertEqual(r['reservation_prefix_checks'][0]['reservation_prefix_sha256'],self.ph)
    def test_pending(self):
        p=self.p/'pending.json';p.write_bytes(ledger_bytes(self.reserved));r=observe_verified(PACKAGE,p,sha(p.read_bytes()),2,[])
        self.assertTrue(r['pending']);self.assertEqual(r['closed'],0)
    def test_historical_complete_transport(self):
        # Real historical payloads, synthetic reservation/prefix/timestamps.
        # This is deliberately not a member of the 63-game cohort.
        _,G=v16.runtime(PACKAGE,self.p)
        root=ROOT/'inputs/v13-fresh';g=2026020614
        j=json.loads((root/f'{g}-play-by-play.json').read_bytes());l=json.loads((root/f'{g}-landing.json').read_bytes())
        fixture=dict(game_id=g,start_utc=j['startTimeUTC'],home=j['homeTeam']['abbrev'],away=j['awayTeam']['abbrev'],home_id=j['homeTeam']['id'],away_id=j['awayTeam']['id'])
        from datetime import timedelta
        at=self.L.date(fixture['start_utc'])+timedelta(hours=48)
        stamp=lambda n:(at+timedelta(minutes=n)).isoformat()
        res=dict(sha256='b'*64,body=dict(at=stamp(0),run_id='SYNTHETIC_HISTORICAL',due_ids=[g],missed_ids=[]))
        row=G.evaluate(fixture,G.mp_rows(root/'shots_2026.zip',{g})[g],j,l)
        raw={n:(root/n).read_bytes() for n in ('shots_2026.zip',f'{g}-landing.json',f'{g}-play-by-play.json')}
        row['source_sha256']={'moneypuck':sha(raw['shots_2026.zip']),'landing':sha(raw[f'{g}-landing.json']),'play-by-play':sha(raw[f'{g}-play-by-play.json'])}
        row=json.loads(json.dumps(row,allow_nan=False))
        files={'reservation.json':res,'durable-readback.json':dict(byte_exact_readback=True,ledger_sha256='a'*64,library_file_id=LEDGER_ID,file_id='file_SYNTHETIC_HISTORICAL',version=2,reservation_sha256=res['sha256'],run_id=res['body']['run_id']),
               'outcome.json':dict(scope='TEST_ONLY',cohort_sha256=COHORT,reservation_sha256=res['sha256'],production_approved=False,rows=[row],completed_utc=stamp(2)),f'{g}-result.json':row,**raw}
        for n,b in raw.items():
            files[n+'.receipt.json']=dict(file=n,url=source_name(n,{g}),started_utc=stamp(0),retrieved_utc=stamp(1),status=200,sha256=sha(b),bytes=len(b))
        b=self.archive(files);a=dict(at=stamp(3),artifact=dict(sha256=sha(b)),rows=[{k:row[k] for k in ('game_id','status','raw_pass','production_approved')}])
        self.assertEqual(batch_preflight(b,res,2,'a'*64,a)['rows'],1)
        p=self.p/'historical.zip';p.write_bytes(b)
        r=v16.batch(p,res,a,dict(fixtures=[fixture]),self.L,G,self.p,LEDGER_ID)
        self.assertEqual(r[0]['diagnostic_route'],'HOLD_EVENT_COVERAGE');self.assertIsNone(r[0]['xg_for_production'])
    def test_wrong_version(self):
        with self.assertRaisesRegex(ValueError,'LEDGER_VERSION_EVENT_COUNT'):ledger_preflight(LEDGER.read_bytes(),ACTIVATED_V1,2)
    def test_wrong_pin(self):
        with self.assertRaisesRegex(ValueError,'LEDGER_PIN_MISMATCH'):ledger_preflight(LEDGER.read_bytes(),'0'*64,1)
    def test_activation_changed_with_new_hash(self):
        l=copy.deepcopy(self.original);l['events'][0]['body']['schedule']='changed';b=ledger_bytes(l)
        with self.assertRaisesRegex(ValueError,'ACTIVATION_PREFIX_BYTES'):ledger_preflight(b,sha(b),1)
    def test_serialization_changed(self):
        b=json.dumps(self.original).encode()
        with self.assertRaisesRegex(ValueError,'LEDGER_SERIALIZATION'):ledger_preflight(b,sha(b),1)
    def test_bad_chain_with_valid_prefix(self):
        l=copy.deepcopy(self.reserved);l['events'][1]['sha256']='f'*64;p=self.p/'bad.json';p.write_bytes(ledger_bytes(l))
        with self.assertRaisesRegex(ValueError,'chain broken'):observe_verified(PACKAGE,p,sha(p.read_bytes()),2,[])
    def test_duplicate_json(self):
        with self.assertRaisesRegex(ValueError,'DUPLICATE_JSON_KEY'):exact_json(b'{"x":1,"x":2}')
    def test_nonfinite_json(self):
        with self.assertRaisesRegex(ValueError,'NON_FINITE_JSON'):exact_json(b'{"x":NaN}')
    def test_wrong_reservation_prefix(self):
        self.fail(lambda f:f['durable-readback.json'].update(ledger_sha256='0'*64),'READBACK_PREFIX_SHA')
    def test_wrong_reservation_version(self):
        self.fail(lambda f:f['durable-readback.json'].update(version=1),'READBACK_VERSION')
    def test_wrong_readback_id(self):
        self.fail(lambda f:f['durable-readback.json'].update(library_file_id='libfile_OTHER'),'READBACK_IDENTITY')
    def test_readback_false(self):
        self.fail(lambda f:f['durable-readback.json'].update(byte_exact_readback=False),'READBACK_IDENTITY')
    def test_bad_manifest(self):
        b=self.archive(manifest_mutator=lambda s:s.replace(s[:64],'0'*64,1))
        with self.assertRaisesRegex(ValueError,'MANIFEST_BYTES'):batch_preflight(b,self.res,2,self.ph,self.close(b))
    def test_duplicate_member(self):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter('ignore');b=self.archive(duplicate=True)
        with self.assertRaisesRegex(ValueError,'ARCHIVE_RESOURCE_OR_PATH'):batch_preflight(b,self.res,2,self.ph,self.close(b))
    def test_outcome_after_close(self):
        self.fail(lambda f:f['outcome.json'].update(completed_utc='2026-12-31T12:18:00Z'),'OUTCOME_TIME_ORDER')
    def test_outcome_before_reservation(self):
        self.fail(lambda f:f['outcome.json'].update(completed_utc='2026-12-31T12:14:00Z'),'OUTCOME_TIME_ORDER')
    def test_outcome_wrong_cohort(self):
        self.fail(lambda f:f['outcome.json'].update(cohort_sha256='0'*64),'OUTCOME_BINDING')
    def test_missing_result(self):
        self.fail(lambda f:f['outcome.json']['rows'][0].update(detail='HTTP failure'),'MISSING_RESULT_FILE')
    def test_mismatching_hold_result(self):
        self.fail(lambda f:f.update({f'{self.g}-result.json':{'game_id':self.g,'status':'HOLD'}}),'ALL_RESULT_FILE_BINDING')
    def test_outside_reservation_source(self):
        self.fail(lambda f:f.update({'9999999999-landing.json':b'x'}),'OUT_OF_RESERVATION_SOURCE')
    def test_outside_reservation_result(self):
        self.fail(lambda f:f.update({'9999999999-result.json':{'game_id':9999999999}}),'OUT_OF_RESERVATION_RESULT')
    def test_missing_source_receipt(self):
        self.fail(lambda f:f.update({'shots_2026.zip':b'x'}),'SOURCE_RECEIPT_MISSING')
    def receipt(self,**kw):
        return dict(file='shots_2026.zip',url=MP_URL,started_utc='2026-12-31T12:15:01Z',retrieved_utc='2026-12-31T12:15:10Z',status=403,bytes=None,sha256=None,error='HTTP 403',**kw)
    def test_valid_failed_receipt(self):
        f=copy.deepcopy(self.files);f['shots_2026.zip.receipt.json']=self.receipt()
        b=self.archive(f);self.assertEqual(batch_preflight(b,self.res,2,self.ph,self.close(b,f))['rows'],5)
    def test_false_success_no_bytes(self):
        self.fail(lambda f:f.update({'shots_2026.zip.receipt.json':{**self.receipt(),'status':200,'error':None}}),'RECEIPT_SUCCESS_WITHOUT_BYTES')
    def test_raw_bytes_mismatch(self):
        self.fail(lambda f:f.update({'shots_2026.zip.receipt.json':{**self.receipt(),'status':200,'error':None,'bytes':1,'sha256':'0'*64},'shots_2026.zip':b'x'}),'RECEIPT_BYTES_BINDING')
    def test_receipt_time_order(self):
        self.fail(lambda f:f.update({'shots_2026.zip.receipt.json':{**self.receipt(),'retrieved_utc':'2026-12-31T12:17:00Z'}}),'RECEIPT_TIME_ORDER')
    def test_receipt_wrong_url(self):
        self.fail(lambda f:f.update({'shots_2026.zip.receipt.json':{**self.receipt(),'url':'https://example.invalid'}}),'RECEIPT_SOURCE_BINDING')
    def test_archive_sha(self):
        b=self.archive();a=self.close(b);a['artifact']['sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'CLOSED_ARTIFACT_SHA'):batch_preflight(b,self.res,2,self.ph,a)
    def test_closed_missing_artifact(self):
        b=self.archive();l=self.L.add(self.reserved,self.c,self.close(b));p=self.p/'closed.json';p.write_bytes(ledger_bytes(l))
        with self.assertRaisesRegex(ValueError,'CLOSED_ARTIFACT_SET'):observe_verified(PACKAGE,p,sha(p.read_bytes()),3,[])
if __name__=='__main__':unittest.main(verbosity=2)
