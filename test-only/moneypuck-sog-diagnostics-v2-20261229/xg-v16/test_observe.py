import json,tempfile,unittest,zipfile
from pathlib import Path
from observe import *
from compare import fresh
ROOT=HERE.parent
IN=ROOT/'inputs/v16'
PACKAGE=next(IN.glob('*.zip'))
LEDGER=IN/'MoneyPuck_varjo63_keruuloki.json'
PIN='ea0ee811fee7d4883bc7f893b0cadf13af12a17204a976016221974566bfb465'
class Tests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.p=Path(self.t.name)
    def test_real_empty(self):
        r=observe(PACKAGE,LEDGER,PIN,[]);self.assertEqual((r['attempted'],r['closed'],r['diagnosed']),(0,0,0));self.assertEqual(r['validation_status'],'WAIT_FOR_PRIMARY_EVIDENCE')
    def test_ledger_hash(self):
        with self.assertRaisesRegex(ValueError,'LEDGER_PIN_MISMATCH'):observe(PACKAGE,LEDGER,'0'*64,[])
    def test_package_hash(self):
        p=self.p/'bad.zip';p.write_bytes(b'bad')
        with self.assertRaisesRegex(ValueError,'RUNTIME_PACKAGE_SHA'):observe(p,LEDGER,PIN,[])
    def test_unlisted_bundle(self):
        p=self.p/'unlisted.zip';p.write_bytes(b'bad')
        with self.assertRaisesRegex(ValueError,'CLOSED_ARTIFACT_SET'):observe(PACKAGE,LEDGER,PIN,[p])
    def test_activation(self):
        with self.assertRaisesRegex(ValueError,'ACTIVATION_BINDING'):activation({'active':None})
        with self.assertRaisesRegex(ValueError,'ACTIVATION_BINDING'):activation({'active':{'automation_id':'fake'}})
    def test_seal(self):
        a=seal(1,dict(status='HOLD',raw_pass=False),'a'*64,dict(diagnostic_route='HOLD_NO_COMPLETE_PRIMARY_EVIDENCE',reason_codes=[]))
        self.assertFalse(a['eligible_for_production']);self.assertFalse(a['auto_accept']);self.assertIsNone(a['xg_for_production'])
        validate=dict(a);h=validate.pop('diagnostic_sha256');self.assertEqual(h,sha(canonical(validate)))
    def test_closed_hold_and_pending(self):
        # SYNTHETIC ONLY: no new real reservations or artifacts.
        L,G=runtime(PACKAGE,self.p);c=L.load_cohort(self.p/'cohort.json');l=json.loads(LEDGER.read_bytes())
        r,_=L.reserve(l,c,'SYNTHETIC_TEST_ONLY',L.date('2026-12-31T12:15:00Z'));res=L.state(r,c)['pending'];rows=[dict(game_id=g,status='HOLD_SOURCE_OR_PARSE',raw_pass=False,production_approved=False) for g in res['body']['due_ids']]
        self.assertEqual(len(rows),5)
        lp=self.p/'ledger.json';lp.write_text(json.dumps(r));pending=observe(PACKAGE,lp,sha(lp.read_bytes()),[])
        self.assertTrue(pending['pending']);self.assertEqual(pending['closed'],0)
        files={'reservation.json':res,'durable-readback.json':dict(reservation_sha256=res['sha256'],run_id=res['body']['run_id'],library_file_id='SYNTHETIC',file_id='SYNTHETIC',byte_exact_readback=True,ledger_sha256='0'*64),'outcome.json':dict(scope='TEST_ONLY',cohort_sha256=COHORT,reservation_sha256=res['sha256'],production_approved=False,rows=rows)}
        data={k:json.dumps(v).encode() for k,v in files.items()};b=self.p/'synth.zip'
        with zipfile.ZipFile(b,'w') as z:
            for k,v in data.items():z.writestr(k,v)
            z.writestr('SHA256SUMS',''.join(f'{sha(v)}  {k}\n' for k,v in data.items()))
        close=dict(type='CLOSE',reservation_sha256=res['sha256'],at='2026-12-31T12:16:00Z',rows=rows,artifact=dict(library_file_id='SYNTHETIC',file_id='SYNTHETIC',sha256=sha(b.read_bytes())))
        new=L.add(r,c,close)
        self.assertEqual(len(L.state(new,c)['done']),5)
        q=batch(b,res,close,c,L,G,self.p,'SYNTHETIC')
        self.assertEqual(len(q),5);self.assertTrue(all(i['diagnostic_route']=='HOLD_NO_COMPLETE_PRIMARY_EVIDENCE' and not i['auto_accept'] for i in q))
        with self.assertRaisesRegex(ValueError,'RESERVATION_READBACK_BINDING'):batch(b,res,close,c,L,G,self.p,'OTHER')
        with self.assertRaisesRegex(ValueError,'CLOSED_ARTIFACT_SHA'):batch(b,res,{**close,'artifact':{**close['artifact'],'sha256':'0'*64}},c,L,G,self.p,'SYNTHETIC')
        lp.write_text(json.dumps(new))
        with self.assertRaisesRegex(ValueError,'CLOSED_ARTIFACT_SET'):observe(PACKAGE,lp,sha(lp.read_bytes()),[])
    def test_source_window_and_hash(self):
        from datetime import datetime,timezone
        parse=lambda s:datetime.fromisoformat(s)
        a=parse('2026-12-31T12:00:00+00:00');b=a+timedelta(minutes=30)
        raw=b'content';r=dict(file='a',url='https://example.invalid/a',started_utc=a.isoformat(),retrieved_utc=(a+timedelta(minutes=1)).isoformat(),status=200,sha256=sha(raw),bytes=len(raw))
        def check(r,pattern=None):
            buf=io.BytesIO()
            with zipfile.ZipFile(buf,'w') as z:z.writestr('a',raw);z.writestr('a.receipt.json',json.dumps(r))
            with zipfile.ZipFile(buf) as z:
                if pattern:
                    with self.assertRaisesRegex(ValueError,pattern):receipt(z,'a','https://example.invalid/a',a,b,parse)
                else:self.assertEqual(receipt(z,'a','https://example.invalid/a',a,b,parse)[1],raw)
        check(r);check({**r,'retrieved_utc':(b+timedelta(seconds=1)).isoformat()},'SOURCE_WINDOW');check({**r,'sha256':'1'*64},'SOURCE_SHA_OR_SIZE');check({**r,'url':'different'},'SOURCE_RECEIPT_IDENTITY')
    def test_complete_batch_replay_historical_fixture(self):
        # SYNTHETIC transport/reservation clocks, REAL historical raw bytes.
        # This is deliberately outside the frozen prospective cohort.
        L,G=runtime(PACKAGE,self.p);root=ROOT/'inputs/v13-fresh';g=2026020614
        j=json.loads((root/f'{g}-play-by-play.json').read_bytes());l=json.loads((root/f'{g}-landing.json').read_bytes())
        f=dict(game_id=g,start_utc=j['startTimeUTC'],home=j['homeTeam']['abbrev'],away=j['awayTeam']['abbrev'],home_id=j['homeTeam']['id'],away_id=j['awayTeam']['id'])
        begin=L.date(f['start_utc'])+timedelta(hours=48);r_at=(begin+timedelta(minutes=1)).isoformat()
        res=dict(sha256='b'*64,body=dict(at=begin.isoformat(),run_id='SYNTHETIC_HISTORICAL',due_ids=[g],missed_ids=[]))
        row=G.evaluate(f,G.mp_rows(root/'shots_2026.zip',{g})[g],j,l)
        raw={n:(root/n).read_bytes() for n in ('shots_2026.zip',f'{g}-landing.json',f'{g}-play-by-play.json')}
        row['source_sha256']={'moneypuck':sha(raw['shots_2026.zip']),'landing':sha(raw[f'{g}-landing.json']),'play-by-play':sha(raw[f'{g}-play-by-play.json'])}
        row=json.loads(json.dumps(row,allow_nan=False))
        files={'reservation.json':res,'durable-readback.json':dict(reservation_sha256=res['sha256'],run_id=res['body']['run_id'],library_file_id='SYNTHETIC',file_id='SYNTHETIC',byte_exact_readback=True,ledger_sha256='0'*64),'outcome.json':dict(scope='TEST_ONLY',cohort_sha256=COHORT,reservation_sha256=res['sha256'],production_approved=False,rows=[row]),f'{g}-result.json':row}
        for n,b in raw.items():
            url=MP_URL if n=='shots_2026.zip' else f"https://api-web.nhle.com/v1/gamecenter/{g}/"+n.removeprefix(f'{g}-').removesuffix('.json')
            files[n+'.receipt.json']=dict(file=n,url=url,started_utc=begin.isoformat(),retrieved_utc=r_at,status=200,sha256=sha(b),bytes=len(b))
        data={**raw,**{k:json.dumps(v).encode() for k,v in files.items()}}
        b=self.p/'historical-transport.zip'
        with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
            for k,v in data.items():z.writestr(k,v)
            z.writestr('SHA256SUMS',''.join(f'{sha(v)}  {k}\n' for k,v in data.items()))
        close=dict(artifact=dict(sha256=sha(b.read_bytes())),rows=[{k:row[k] for k in ('game_id','status','raw_pass','production_approved')}])
        out=batch(b,res,close,dict(fixtures=[f]),L,G,self.p,'SYNTHETIC')
        self.assertEqual(len(out),1);self.assertEqual(out[0]['diagnostic_route'],'HOLD_EVENT_COVERAGE');self.assertEqual(out[0]['frozen_raw_gate_status'],row['status']);self.assertIsNone(out[0]['xg_for_production'])
    def test_retrospective_diagnostic_41(self):
        # REAL historical evidence, NOT prospective validation.
        v14=json.loads((ROOT/'v14/diagnostics_TEST_ONLY.json').read_text());old={i['game']:i for i in v14['items']}
        v,raw,src=fresh(ROOT/'inputs/v13-fresh',old)
        for g,prior in old.items():
            new=diagnostic(g,raw[g],v['games'][g],src[g,'landing'],src[g,'play-by-play'])
            for k in ('diagnostic_route','reason_codes','unresolved_event_ids','diagnostic_published_xg_not_recomputed','diagnostic_exposed_xg_not_delta','exposure_counts'):self.assertEqual(new[k],prior[k],(g,k))
if __name__=='__main__':unittest.main(verbosity=2)
