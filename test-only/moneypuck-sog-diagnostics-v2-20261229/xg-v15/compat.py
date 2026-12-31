"""Offline TEST_ONLY compatibility replay of unchanged production Python."""
import argparse,ast,csv,io,json,sys,tempfile,zipfile,subprocess,textwrap,math,hashlib,copy
from pathlib import Path
from collections import Counter,defaultdict
from datetime import datetime,timedelta
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/('xg-v14' if (HERE.parent/'xg-v14').exists() else 'v14')))
from sidecar import history,unpack_new,ORIGINAL,ORIGINAL_MEMBER,NEW
from detector import sha,require,canonical
COL='5249559100b8e5c9b56842819e83a9ab0f2c4c393d5ae25d6e89d74ac52a5475'
MER='7f1d931a39a02ab3f7eca16b383eee9cd8568736c98cb8c2431598213896ee5a'
MARKETS={'153':['153','154','155'],'1526':['1526','1527'],'1530':['1530','1531']}
def extract(path,digest,anchor):
    b=path.read_bytes();require(sha(b)==digest,'WORKFLOW_SNAPSHOT_SHA')
    s=b.decode().splitlines();i=next(i for i,line in enumerate(s) if anchor in line)
    j=next(j for j in range(i+1,len(s)) if s[j].strip()=='PY')
    return textwrap.dedent('\n'.join(s[i+1:j]))+'\n'
def collector():
    require(sha((HERE/'collector_snapshot.yml').read_bytes())==COL,'WORKFLOW_SNAPSHOT_SHA')
    # Select the actual download/validate heredoc, not results check.
    raw=(HERE/'collector_snapshot.yml').read_text();section=raw.split('- name: Download and validate MoneyPuck xG',1)[1]
    s=section.splitlines();i=next(i for i,line in enumerate(s) if "python <<'PY'" in line);j=next(j for j in range(i+1,len(s)) if s[j].strip()=='PY')
    code=textwrap.dedent('\n'.join(s[i+1:j]))+'\n'
    tree=ast.parse(code);names={'check','team','game_id','load_shots','summarize'}
    nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
    require({n.name for n in nodes}==names,'COLLECTOR_FUNCTIONS')
    ns=dict(csv=csv,io=io,zipfile=zipfile,math=math,defaultdict=defaultdict,SEASON=2026,FIELDS={'shotID','game_id','period','teamCode','homeTeamCode','awayTeamCode','xGoal','goal','event'})
    # Copy FIELDS and SEASON from pinned script, not a local replacement.
    for n in tree.body:
        if isinstance(n,ast.Assign) and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ('FIELDS','SEASON'):ns[n.targets[0].id]=ast.literal_eval(n.value)
    exec(compile(ast.Module(body=nodes,type_ignores=[]),'pinned_collector_definitions','exec'),ns)
    return ns,sha(code.encode())
def dump(p,v):p.write_text(json.dumps(v,allow_nan=False,sort_keys=True))
def archive_for(records,source):
    return dict(source_sha256=source,records=records,counts=dict(Counter(r['status'] for r in records)))
def fixtures(co,refs,root):
    receipts={(r['game'],r['kind']):r for r in json.loads((root/'receipts.json').read_text())}
    results={};odds=[]
    for g in sorted(co):
        fid=refs[g]['archived_fixture_id'];p=root/f'{g}-landing.json';b=p.read_bytes();rr=receipts[g,'landing'];require(sha(b)==rr['sha256'],'LANDING_SHA')
        u=json.loads(b);require(u['id']==g,'GAME_ID');h=u['homeTeam']['abbrev'];a=u['awayTeam']['abbrev'];goals=[[0,0] for _ in range(3)]
        for block in u['summary']['scoring']:
            pd=block['periodDescriptor']
            if pd['periodType']!='REG':continue
            for z in block['goals']:
                t=z['teamAbbrev']['default'];require(t in (h,a),'TEAM');goals[pd['number']-1][int(t==a)]+=1
        start=u['startTimeUTC']
        results[fid]=dict(fixture_id=fid,status='verified',nhl_game_id=g,home_60=sum(z[0] for z in goals),away_60=sum(z[1] for z in goals),periods={str(i+1):z for i,z in enumerate(goals)},official_payload=u,start_utc=start,source=rr['url'],checked_at_utc=rr['utc'],source_sha256=rr['sha256'])
        # Entire odds scaffold is synthetic, fixed early timestamp and prices.
        stamp='2026-11-30T00:00:00Z';require(datetime.fromisoformat(stamp)<datetime.fromisoformat(start),'SYNTHETIC_BEFORE_START')
        markets={k:dict(marketActive=True,outcomes={o:dict(players={'0':dict(price=2.0,active=True,bookmakerChangedAt=stamp,changedAt=stamp)}) for o in vals}) for k,vals in MARKETS.items()}
        odds.append(dict(fixtureId=fid,startTime=start,participant1Abbr=h,participant2Abbr=a,sportId=15,tournamentId=234,statusId=0,bookmakerOdds={'unibet':dict(bookmakerIsActive=True,suspended=False,markets=markets)}))
    return results,odds
def fresh_collect(ns,results,root):
    receipt=json.loads((root/'mp-receipt.json').read_text());blob=(root/'shots_2026.zip').read_bytes();require(sha(blob)==receipt['sha256'],'MP_SHA')
    grouped=ns['load_shots'](blob,{r['nhl_game_id'] for r in results.values()});records=[]
    for fid,r in sorted(results.items()):
        g=r['nhl_game_id'];x=dict(fixture_id=fid,nhl_game_id=g,status='missing',source='MoneyPuck.com',scope='postgame_regulation_periods_1_3',source_url=receipt['url'],source_sha256=receipt['sha256'],fetched_at_utc=receipt['utc'])
        if grouped.get(g):
            try:x.update(ns['summarize'](grouped[g],r),status='verified')
            except (ValueError,KeyError,TypeError) as e:x.update(status='rejected',reason=str(e))
        records.append(x)
    return archive_for(records,receipt['sha256'])
def execute(root,code,results,odds,archive,sidecar=None,misplace=False):
    data=root/'data';(data/'general_results').mkdir(parents=True);(data/'moneypuck_xg').mkdir()
    dump(data/'general_results/latest.json',results);dump(data/'moneypuck_xg/20261229T134958988457Z.json',archive)
    raw=data/'NHL_raw_20261201_050126.json';dump(raw,odds)
    dump(data/'NHL_report_20261201_050126.json',dict(success=True,http_status=200,bookmaker='unibet',tournamentId=234,raw_file=str(raw.relative_to(root)),timestamp='2026-11-30T00:00:00Z',response_received_utc='2026-11-30T00:00:01Z',request_started_utc='2026-11-30T00:00:00Z'))
    (root/'merge.py').write_text(code)
    if sidecar is not None and not misplace:
        q=root/'test-only';q.mkdir();(q/'diagnostics_TEST_ONLY.json').write_bytes(sidecar)
    tracked=[p for p in data.rglob('*') if p.is_file()];before={str(p.relative_to(root)):sha(p.read_bytes()) for p in tracked}
    if misplace:(data/'moneypuck_xg/zz_diagnostics_TEST_ONLY.json').write_bytes(sidecar)
    proc=subprocess.run([sys.executable,'-I',str(root/'merge.py')],cwd=root,capture_output=True,text=True,timeout=30)
    require(before=={str(p.relative_to(root)):sha(p.read_bytes()) for p in tracked},'INPUT_MUTATED')
    output=data/'research/latest.csv';quality=data/'research/quality.json'
    if misplace:
        require(proc.returncode!=0 and not output.exists() and not quality.exists() and "KeyError: 'records'" in proc.stderr,'MISPLACEMENT_NOT_REJECTED')
        return dict(returncode=proc.returncode,output_written=False,missing_records_error=True,inputs_unchanged=True)
    require(proc.returncode==0,'MERGE_FAILED:'+proc.stderr)
    q=json.loads(quality.read_text());rows=list(csv.DictReader(output.open()));per={r['fixture_id']:dict(xg_status=r['xg_status'],research_ready=r['research_ready'],complete_postgame=r['complete_postgame']) for r in rows}
    return dict(returncode=proc.returncode,csv_sha256=sha(output.read_bytes()),quality_sha256=sha(quality.read_bytes()),quality=q,per_fixture=per,inputs_unchanged=True)
def run(old,artifact,new,sidecar):
    co,refs=history(old,artifact);s=sidecar.read_bytes();diagnostics=json.loads(s)
    require(diagnostics['scope']=='TEST_ONLY' and diagnostics['production_ingestion_allowed'] is False and len(diagnostics['items'])==len(co),'SIDECAR_SCHEMA')
    for item in diagnostics['items']:
        require(item['eligible_for_production'] is False and item['xg_for_production'] is None and item['auto_accept'] is False,'SIDECAR_GATE')
        z=dict(item);h=z.pop('diagnostic_sha256');require(sha(canonical(z))==h,'SIDECAR_SHA')
        require(item['historical_archive']==refs[item['game']],'HISTORY_BIND')
    ns,ch=collector();merge=extract(HERE/'merge_snapshot.yml',MER,'cat > "$RUNNER_TEMP/nhl_research_merge.py"')
    with tempfile.TemporaryDirectory(prefix='mp-v15-') as td:
        root=Path(td);fresh=root/'fresh';fresh.mkdir();unpack_new(new,fresh);results,odds=fixtures(co,refs,fresh)
        with zipfile.ZipFile(artifact) as z:original=json.loads(z.read(ORIGINAL_MEMBER))
        live=fresh_collect(ns,results,fresh)
        runs={}
        for label,archive in (('historical_archive',original),('fresh_collector_offline',live)):
            left=root/(label+'_baseline');right=root/(label+'_sidecar')
            a=execute(left,merge,results,odds,archive);b=execute(right,merge,results,odds,archive,s)
            require(a==b,'SIDECAR_ALTERED_MERGE')
            runs[label]=dict(baseline=a,sidecar=b,byte_identical=True,collector_archive_counts=archive['counts'],collector_would_fail=bool(archive['counts'].get('rejected') or not archive['counts'].get('verified')))
        bad=execute(root/'misplaced',merge,results,odds,original,s,misplace=True)
    divergent=[]
    for item in diagnostics['items']:
        fid=item['historical_archive']['archived_fixture_id']
        status=runs['fresh_collector_offline']['baseline']['per_fixture'][fid]['xg_status']
        if status=='verified' and item['diagnostic_route']!='HOLD_NO_DISCREPANCY_OBSERVED':
            divergent.append(dict(game=item['game'],cohort=item['cohort'],offline_gate_status=status,diagnostic_route=item['diagnostic_route'],reason_codes=item['reason_codes'],unresolved_event_ids=item['unresolved_event_ids']))
    return dict(fresh_gate_verified_with_diagnostic_difference=divergent,scope='TEST_ONLY',production_main_commit='ead05c4a37e531dfd97718cb617125f4bea77718',collector_workflow_sha256=COL,merge_workflow_sha256=MER,collector_python_sha256=ch,merge_python_sha256=sha(merge.encode()),sidecar_sha256=sha(s),fixtures=len(results),synthetic_odds=True,real_archived_xg_and_fresh_nhl=True,runs=runs,misplaced_sidecar=bad,new_accepted=0,odds_papi_credits=0,production_approved=False)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('old','artifact','new','sidecar','out'):p.add_argument('--'+arg,type=Path,required=True)
    a=p.parse_args();r=run(a.old,a.artifact,a.new,a.sidecar)
    with a.out.open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print({k:(v['collector_archive_counts'],v['baseline']['quality']['xg_status'],v['byte_identical']) for k,v in r['runs'].items()},r['misplaced_sidecar'])
