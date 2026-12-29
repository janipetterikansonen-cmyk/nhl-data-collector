"""Offline-only game-bound name-evidence ledger. No normalization or approval."""
import pathlib as P0, collections as C, hashlib, json, zipfile, sys, re
import fehervary_comparison as fc
from shift_diagnostic import verify
from html_shift_adapter import parse, key as adapter_key
P=P0.Path
PIN={
 'batch-01.zip':'ee400ddce85f93ba84ff8c1d48482553546c49fb415b1f477e8f8683dc592e15',
 'batch-02.zip':'34dd48069cfc5fb14e3a64645e049f233b2e1bacd3156261e4d2e92d2f361eab',
 'adapter-run.zip':'9dc64d4d64f0af82962961a7dc9cbd09895238584f2ba054f2fdf910c6d3a71a',
 'stage13-run.zip':'a6ab11f338ef2cdd21954a333cf2e8dd9350348777cbef13ae9be6ba061eaf54',
 'stage15-run.zip':'155d7261a57b3406a40e6e415159d4924da436b89d0399925cbf141c7ad8982c'}
PAIR={
8477919:('Freddy Gaudreau','Frederick Gaudreau','first_name_variant'),
8478136:('Jacob Middleton','Jake Middleton','first_name_variant'),
8478840:('William Borgen','Will Borgen','first_name_variant'),
8479705:('Jeff Viel','Jeffrey Viel','first_name_variant'),
8479976:('Juuso Valimaki','Juuso Välimäki','diacritic_presentation'),
8480796:('Martin Fehervary','Martin Fehérváry','diacritic_presentation'),
8482447:('Leevi Merilainen','Leevi Meriläinen','diacritic_presentation'),
8482765:('Isak RosÃ©n','Isak Rosen','mixed_encoding_and_presentation'),
8483476:('Jonathan Lekkerimaki','Jonathan Lekkerimäki','diacritic_presentation'),
8484958:('Maksim Tsyplakov','Maxim Tsyplakov','spelling_variant')}
FEH_GAMES={2026020093,2026020106,2026020121,2026020144}
SCOPE='TEST_ONLY_EXACT_GAME_BOUND_NAME_EVIDENCE_V1'
def require(ok,msg):
 if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def load(z,n):return json.loads(z.read(n))
def open_pinned(p):
 p=P(p);require(p.name in PIN and sha(p.read_bytes())==PIN[p.name],'archive digest/name')
 z=zipfile.ZipFile(p); ns=z.namelist()
 require(z.testzip() is None and len(ns)==len(set(ns)) and all(not P(x).is_absolute() and '..' not in P(x).parts for x in ns),'archive integrity')
 pairs=[l.split(maxsplit=1) for l in z.read('SHA256SUMS').decode().splitlines()]
 m={n.lstrip('*').removeprefix('./'):h for h,n in pairs}
 require(len(pairs)==len(m) and set(m)==set(ns)-{'SHA256SUMS'} and all(sha(z.read(n))==h for n,h in m.items()),'archive manifest')
 return z
def receipt_check(z,g):
 r=load(z,f'{g}/receipt.json')
 require(r['id']==g and r['scope']=='TEST_ONLY' and r['production_approved'] is False,'receipt scope/id')
 for role,n in [('before','official-before'),('after','official-after'),('fast_pbp','fast-pbp-source'),('fast_shift','fast-shift-source')]:
  body=z.read(f'{g}/{n}.json');q=r[role]
  require(q['sha256']==sha(body) and q['bytes']==len(body) and q['status']==200,'source receipt digest/status')
 require(r['fast_raw_sha256']==sha(z.read(f'{g}/fast-raw.json')) and r['direct_lineage_sha256']==sha(z.read(f'{g}/direct-lineage.json')),'raw/lineage digest')
 return r
def raw_tokens(row,side):
 return fc.tokens(row,side)
def pos(r):return r['positionCode']
def target_entry(p,shift,raw,i):
 g=p['id'];r=fc.roster(p);sm=fc.source_map(shift,r,g)
 require(i in r and i in sm and i in PAIR,'unknown player')
 source,canon,kind=PAIR[i];team,jersey,rname=r[i]
 require(rname==canon and sm[i]==source,'unexpected exact name pair')
 require(team in (p['homeTeam']['id'],p['awayTeam']['id']),'team not in match')
 require(sum(v[0]==team and v[1]==jersey for v in r.values())==1,'ambiguous sweater number')
 require(not any(j!=i and (v[2] in (source,canon) or sm.get(j) in (source,canon)) for j,v in r.items()),'ambiguous name across IDs')
 a=[x for x in shift['data'] if x.get('playerId')==i and x['typeCode']==517]
 require(a and all(x['gameId']==g and x['teamId']==team and fc.sm(x)==source and x['detailCode']==0 for x in a),'shift identity')
 require(len(set(fc.key(x) for x in a))==len(a) and sorted(x['shiftNumber'] for x in a)==list(range(1,len(a)+1)),'duplicate/missing shifts')
 for x in a:
  period=x['period'];start=fc.sec(x['startTime']);end=fc.sec(x['endTime']);dur=fc.sec(x['duration'])
  require(period in (1,2,3,4) and 0<=start<end<=(1200 if period<=3 else 300) and end-start==dur,'shift clock/duration')
  if period==4:require(p['gameOutcome']['lastPeriodType'] in ('OT','SO'),'unexpected overtime')
 # Verify exact ordered ID-bearing CHANGE tokens and their independently recorded shift clock.
 found={s:C.Counter() for s in ('on','off')}
 for row in raw:
  if row['event_type']!='CHANGE':continue
  require(row['description']==fc.description(row),'description mismatch')
  for side in ('on','off'):
   for pid,n in raw_tokens(row,side):
    if pid==i:
     require(n==source,'raw target name mismatch')
     found[side][(row['period'],row['period_seconds'])]+=1
    elif n in (source,canon):raise ValueError('target display attached to different ID')
 for side in ('on','off'):
  want=C.Counter((x['period'],fc.sec(x['startTime' if side=='on' else 'endTime'])) for x in a)
  require(want==found[side],'raw CHANGE shifts mismatch')
 order=sorted(a,key=lambda x:(x['period'],fc.sec(x['startTime']),x['shiftNumber']))
 last={}
 for x in order:
  period=x['period'];start=fc.sec(x['startTime'])
  require(start>=last.get(period,0),'overlapping player shifts')
  last[period]=fc.sec(x['endTime'])
 return {'gameId':g,'playerId':i,'teamId':team,'jersey':jersey,'source_name':source,'roster_name':canon,'classification':kind,'date':p['gameDate'],'away':p['awayTeam']['abbrev'],'home':p['homeTeam']['abbrev'],'season':p['season'],'last_period_type':p['gameOutcome']['lastPeriodType'],'position':pos(next(x for x in p['rosterSpots'] if x['playerId']==i)),'shifts':len(a),'regulation_shifts':sum(x['period']<=3 for x in a),'overtime_shifts':sum(x['period']==4 for x in a),'change_refs':{s:sum(c.values()) for s,c in found.items()},'shift_key_sha256':sha(json.dumps(sorted(map(fc.key,a)),separators=(',',':'),ensure_ascii=False).encode()),'identity_check':'ARCHIVED_ID_TEAM_JERSEY_CLOCK_EXACT','evidence_tier':'ARCHIVED_SOURCE_ONLY','strict_raw_gate':'UNCHANGED','live_use_allowed':False,'production_approved':False}
def html_proof(z,g,entry):
 d=str(g);a=f'replay/{g}-archived-json';b=f'replay/{g}-html-derived'
 p=load(z,d+'/pbp.json');s=load(z,d+'/fast-shift-source.json')
 require(sha(z.read(d+'/pbp.json'))==entry['pbp_sha256'] and sha(z.read(d+'/fast-shift-source.json'))==entry['shift_sha256'],'HTML baseline source mismatch')
 side='home' if p['homeTeam']['id']==entry['teamId'] else 'away'
 require(p[side+'Team']['id']==entry['teamId'],'wrong target side')
 html=z.read(d+'/'+side+'.raw');rc=load(z,d+'/'+side+'.receipt.json')
 require(rc['sha256']==sha(html) and rc['bytes']==len(html) and rc['status']==200 and rc['curl_rc']==0 and not rc['duplicate_date_or_age'],'HTML receipt')
 # Full previous replay outputs checked rather than treating name match as xG evidence.
 left=load(z,a+'/fast-raw.json');right=load(z,b+'/fast-raw.json');derived=load(z,d+'/derived-shifts.json')
 require(sha(z.read(d+'/fast-raw.json'))==entry['raw_sha256'] and left==load(z,d+'/fast-raw.json'),'archived raw baseline')
 result=fc.targeted_control(left,right,p,s,derived,html,g)
 require(result['target_shifts']==entry['shifts'] and result['target_tokens']==sum(entry['change_refs'].values()),'HTML target shift/reference mismatch')
 for n in ('fast-events.json','direct-lineage.json','features.json'):
  require(load(z,a+'/'+n)==load(z,b+'/'+n),'HTML vs JSON replay mismatch '+n)
  if n!='features.json':require(load(z,d+'/'+n)==load(z,a+'/'+n),'original replay mismatch '+n)
 return {'archive':z.filename.split('/')[-1],'html_sha256':sha(html),'html_side':side,'xg_events':len(load(z,a+'/fast-events.json')),'target_tokens':result['target_tokens'],'strict_raw_gate':'HOLD'}
def supplemental(z,g,i,heading):
 # Previously HOLD/untouched matches are outside accepted corpus and never map entries.
 p=load(z,f'{g}/pbp.json');r=fc.roster(p);src,canon,kind=PAIR[i]
 team,jersey,name=r[i];require(name==canon and team==p['homeTeam']['id'],'supplemental roster id/name')
 b=z.read(f'source/{g}/home.raw');rc=load(z,f'source/{g}/home.receipt.json')
 require(rc['sha256']==sha(b) and rc['status']==200 and rc['bytes']==len(b),'supplemental HTML receipt')
 require(b.count(heading.encode())==1,'source heading not unique')
 report=next(x for x in load(z,'adapter-report.json')['games'] if x['id']==g)
 require(report['status']=='STRUCTURAL_CANDIDATE' and i in report['sides']['home']['alias_player_ids'],'supplemental adapter identity')
 s=load(z,f'source/{g}/shift.raw');require(s['total']==0 and len(s['data'])==0,'supplemental shift not empty')
 return {'gameId':g,'playerId':i,'teamId':team,'jersey':jersey,'source_heading':heading,'roster_name':canon,'previous_group':report['group'],'html_sha256':sha(b),'source_shift_rows':0,'status':'HTML_HEADING_ONLY_NOT_ENROLLED','reason':'empty shift JSON; cannot compare raw or xG'}
def build(paths):
 entries=[];seen=set();pairs=C.Counter();manifests=[]
 for path in paths[:2]:
  with open_pinned(path) as z:
   manifests.append({'archive':P(path).name,'sha256':PIN[P(path).name],'members':len(z.namelist())-1})
   for n in sorted(z.namelist()):
    if not n.endswith('/snapshot-verification.json'):continue
    g=int(n.split('/')[0]);v=load(z,n)
    require(g not in seen and v['id']==g and v['status']=='RESEARCH_SOURCE_SNAPSHOT_VERIFIED' and not v['production_approved'],'verified corpus')
    seen.add(g);receipt_check(z,g)
    p0,p1,p2=(load(z,f'{g}/{x}.json') for x in ('official-before','official-after','fast-pbp-source'))
    r=fc.exact_rosters(p0,p1,p2,g);s=load(z,f'{g}/fast-shift-source.json');sm=fc.source_map(s,r,g);raw=load(z,f'{g}/fast-raw.json')
    for i,name in sm.items():
     can=r[i][2]
     if name==can or fc.reversible(name,can):continue
     e=target_entry(p2,s,raw,i)
     e.update(archive=P(path).name,archive_sha256=PIN[P(path).name],pbp_sha256=sha(z.read(f'{g}/fast-pbp-source.json')),shift_sha256=sha(z.read(f'{g}/fast-shift-source.json')),raw_sha256=sha(z.read(f'{g}/fast-raw.json')),lineage_sha256=sha(z.read(f'{g}/direct-lineage.json')))
     entries.append(e);pairs[i]+=1
 require(len(seen)==45 and len(entries)==24 and set(pairs)==set(PAIR),'corpus/map expected coverage')
 require({e['gameId'] for e in entries if e['playerId']==8480796}==FEH_GAMES,'Fehervary scope')
 with open_pinned(paths[2]) as z:
  manifests.append({'archive':P(paths[2]).name,'sha256':PIN[P(paths[2]).name],'members':len(z.namelist())-1})
  supplements=[supplemental(z,2026020154,8478840,'17 BORGEN, WILLIAM'),supplemental(z,2026020357,8477919,'89 GAUDREAU, FREDDY')]
 for path,gs in [(paths[3],{2026020106}),(paths[4],FEH_GAMES-{2026020106})]:
  with open_pinned(path) as z:
   manifests.append({'archive':P(path).name,'sha256':PIN[P(path).name],'members':len(z.namelist())-1})
   for e in entries:
    if e['playerId']==8480796 and e['gameId'] in gs:
     e['html_proof']=html_proof(z,e['gameId'],e);e['evidence_tier']='HTML_REPLAY_EXACT_DIAGNOSTIC';e['strict_raw_gate']='HOLD'
 require(sum(e['evidence_tier']=='HTML_REPLAY_EXACT_DIAGNOSTIC' for e in entries)==4,'HTML proof scope')
 return {'schema':SCOPE,'scope':'TEST_ONLY','production_approved':False,'accepted_new_snapshots':0,'live_use_allowed':False,'original_gate_unchanged':True,'nhl_calls':0,'odds_papi_credits':0,'corpus_games':45,'archive_manifest':manifests,'entries':sorted(entries,key=lambda x:(x['gameId'],x['playerId'])),'supplemental_outside_corpus':supplements}
KEYS=('gameId','playerId','teamId','jersey','source_name','roster_name','season','last_period_type','pbp_sha256','shift_sha256','raw_sha256','lineage_sha256')
def lookup(manifest,observation):
 """Returns evidence label only; no altered or remapped source, no raw-gate override."""
 require(manifest['schema']==SCOPE and manifest['scope']=='TEST_ONLY' and manifest['production_approved'] is False and manifest['live_use_allowed'] is False and manifest['original_gate_unchanged'] is True,'unsafe map')
 require(set(observation)==set(KEYS),'observation schema')
 entries=[e for e in manifest['entries'] if e['gameId']==observation['gameId'] and e['playerId']==observation['playerId']]
 if len(entries)!=1:return {'status':'HOLD_UNKNOWN_OR_AMBIGUOUS','production_approved':False}
 e=entries[0]
 if any(e[k]!=observation[k] for k in KEYS):return {'status':'HOLD_IDENTITY_OR_EVIDENCE_MISMATCH','production_approved':False}
 require(e['production_approved'] is False and e['live_use_allowed'] is False,'unsafe entry')
 require(e['evidence_tier'] in ('ARCHIVED_SOURCE_ONLY','HTML_REPLAY_EXACT_DIAGNOSTIC'),'unknown evidence tier')
 if e['evidence_tier']=='HTML_REPLAY_EXACT_DIAGNOSTIC':
  require(e['playerId']==8480796 and e['gameId'] in FEH_GAMES and e['last_period_type']=='REG' and e['strict_raw_gate']=='HOLD','unsupported HTML evidence tier')
  proof=e.get('html_proof',{});require(proof.get('strict_raw_gate')=='HOLD' and proof.get('target_tokens')==sum(e['change_refs'].values()) and len(proof.get('html_sha256',''))==64,'missing HTML proof')
 return {'status':'HTML_REPLAY_EXACT_DIAGNOSTIC' if e['evidence_tier']=='HTML_REPLAY_EXACT_DIAGNOSTIC' else 'HOLD_ARCHIVED_SOURCE_ONLY','production_approved':False,'strict_raw_gate':'HOLD_OR_UNCHANGED'}
def load_frozen(path,expected_sha):
 b=P(path).read_bytes();require(sha(b)==expected_sha,'name map SHA mismatch')
 return json.loads(b)
if __name__=='__main__':
 m=build([P(x) for x in sys.argv[1:]])
 print(json.dumps(m,ensure_ascii=False,sort_keys=True,indent=2))
