"""Offline diagnostic only. Never writes source data or changes enrollment/raw gate."""
import collections as C, hashlib, json, pathlib, re, sys, zipfile
P=pathlib.Path
SCOPE="TEST_ONLY_NAME_PRESENTATION_DIAGNOSTIC"
PINS={
 'batch-01.zip':'ee400ddce85f93ba84ff8c1d48482553546c49fb415b1f477e8f8683dc592e15',
 'batch-02.zip':'34dd48069cfc5fb14e3a64645e049f233b2e1bacd3156261e4d2e92d2f361eab',
 'stage13-run.zip':'a6ab11f338ef2cdd21954a333cf2e8dd9350348777cbef13ae9be6ba061eaf54'
}
PID=8480796; TEAM=15; NUMBER=42; GAME=2026020106
LEFT='Martin Fehervary'; RIGHT='Martin Fehérváry'
TARGET_GAMES={2026020093,2026020106,2026020121,2026020144}
DISPLAY={'players_on','players_off','description'}
def req(ok, why):
 if not ok: raise ValueError(why)
def sha(b):return hashlib.sha256(b).hexdigest()
def j(z,n):return json.loads(z.read(n))
def open_pinned(p):
 p=P(p);req(p.name in PINS and sha(p.read_bytes())==PINS[p.name],'wrong archive SHA')
 z=zipfile.ZipFile(p); n=z.namelist()
 req(z.testzip() is None and len(n)==len(set(n)) and all(not P(x).is_absolute() and '..' not in P(x).parts for x in n),'unsafe or corrupt zip')
 pairs=[line.split(maxsplit=1) for line in z.read('SHA256SUMS').decode().splitlines()]
 m={x.removeprefix('./').lstrip('*'):h for h,x in pairs}
 req(len(m)==len(pairs) and set(m)==set(n)-{'SHA256SUMS'} and all(sha(z.read(x))==h for x,h in m.items()),'manifest mismatch')
 return z
def nm(r):return r['firstName']['default']+' '+r['lastName']['default']
def sm(s):return s['firstName']+' '+s['lastName']
def roster(p):
 d={}
 for r in p['rosterSpots']:
  i=r['playerId'];req(i not in d,'duplicate roster playerId')
  d[i]=(r['teamId'],r['sweaterNumber'],nm(r))
 return d
def source_map(s,p,g):
 names=C.defaultdict(set)
 for x in s['data']:
  if x['typeCode']!=517:continue
  i=x['playerId'];req(x['gameId']==g and i in p and x['teamId']==p[i][0],'shift game/team/player mismatch')
  names[i].add(sm(x))
 req(all(len(v)==1 for v in names.values()),'mixed name for same player in same shift source')
 return {i:next(iter(v)) for i,v in names.items()}
def reversible(s,r):
 if s==r:return False
 for codec in ('latin-1','cp1252'):
  try:
   if s.encode(codec).decode('utf8')==r and r.encode('utf8').decode(codec)==s:return True
  except UnicodeError:pass
 return False
def tokens(row,side):
 s=row['players_'+side];ids=row['ids_'+side]
 if s=='None':
  req(ids=='0','none/ID mismatch');return []
 a=s.split(', ');b=ids.split(', ')
 req(len(a)==len(b) and all(t.isdigit() and int(t)>0 for t in b) and len(b)==len(set(b)),'name/ID count or duplicates')
 return list(zip(map(int,b),a))
def description(row):
 return 'ON: '+row['players_on']+'; OFF: '+row['players_off']
def key(x):return tuple(x[k] for k in ('gameId','teamId','playerId','period','shiftNumber','startTime','endTime','duration'))
def sec(s):
 a,b=map(int,s.split(':'));req(a>=0 and 0<=b<60,'clock');return a*60+b
def person_shifts(s,g,expected):
 a=[x for x in s['data'] if x.get('playerId')==PID and x['typeCode']==517]
 req(a and all(x['gameId']==g and x['teamId']==TEAM and sm(x)==expected and sec(x['endTime'])-sec(x['startTime'])==sec(x['duration'])>0 for x in a),'person shift identity/duration/name')
 req(len(set(key(x) for x in a))==len(a),'duplicate person shift')
 req(sorted(x['shiftNumber'] for x in a)==list(range(1,len(a)+1)),'person shift numbers')
 return a
def event_keys(a,side):
 return C.Counter((x['period'],sec(x['startTime' if side=='on' else 'endTime'])) for x in a)
def raw_refs(raw,a,expected):
 ct=C.Counter(); found={'on':C.Counter(),'off':C.Counter()}
 for row in raw:
  if row['event_type']!='CHANGE':continue
  req(row['description']==description(row),'bad description')
  for side in ['on','off']:
   for i,n in tokens(row,side):
    if i==PID:
     req(n==expected,'unexpected target display name')
     found[side][(row['period'],row['period_seconds'])]+=1
     ct[side]+=1
    elif n in (LEFT, RIGHT):raise ValueError('target display attached to a different ID')
 for side in ['on','off']:req(found[side]==event_keys(a,side),'change event clocks do not match shifts')
 return dict(ct)
def exact_rosters(p0,p1,p2,g):
 req(all(p['id']==g for p in (p0,p1,p2)),'PBP game mismatch')
 a,b,c=map(roster,(p0,p1,p2));req(a==b==c,'roster before/after/fast mismatch')
 return a
def receipt_check(z,g):
 r=j(z,f'{g}/receipt.json')
 req(r['id']==g and r['scope']=='TEST_ONLY' and r['production_approved'] is False,'receipt scope/id')
 for role,n in [('before','official-before'),('after','official-after'),('fast_pbp','fast-pbp-source'),('fast_shift','fast-shift-source')]:
  body=z.read(f'{g}/{n}.json');q=r[role]
  req(q['sha256']==sha(body) and q['bytes']==len(body) and q['status']==200,'source receipt digest/status')
 return r
def targeted_control(left,right,p,s,derived,html,g):
 # Exception is game-bound, exact pair only, and only diagnostic. No transliteration.
 req(g in TARGET_GAMES and p['id']==g,'not fixed HTML control')
 r=roster(p);sm0=source_map(s,r,g);sm1=source_map(derived,r,g)
 req(r[PID]==(TEAM,NUMBER,RIGHT) and sm0[PID]==LEFT and sm1[PID]==RIGHT,'target identity/source name mismatch')
 req(re.findall(rb'class="playerHeading \+ border" colspan="8">42 FEHERVARY, MARTIN</td>',html)==[b'class="playerHeading + border" colspan="8">42 FEHERVARY, MARTIN</td>'],'HTML heading not unique/exact')
 a=person_shifts(s,g,LEFT);b=person_shifts(derived,g,RIGHT)
 req(C.Counter(map(key,a))==C.Counter(map(key,b)),'source vs HTML target shift mismatch')
 refs0=raw_refs(left,a,LEFT);refs1=raw_refs(right,b,RIGHT)
 req(refs0==refs1,'target change counts')
 req(len(left)==len(right),'raw length');counts=C.Counter(); rows=0; other_rows=0
 for ix,(x,y) in enumerate(zip(left,right)):
  if x==y:continue
  rows+=1;req(set(x)==set(y),'raw schema');delta={k for k in x if x[k]!=y[k]}
  req(x['event_type']==y['event_type']=='CHANGE' and delta<=DISPLAY,'non-display or non-CHANGE difference')
  req(x['description']==description(x) and y['description']==description(y),'description mismatch')
  for side in ['on','off']:
   t0,t1=tokens(x,side),tokens(y,side)
   req([i for i,n in t0]==[i for i,n in t1],'player IDs/order changed')
   for (i,n),(ii,m) in zip(t0,t1):
    if n==m:continue
    req(i in sm0 and n==sm0[i] and m==r[i][2] and sm1[i]==m,'unbound display change')
    if i==PID:
     req(n==LEFT and m==RIGHT and r[i]==(TEAM,NUMBER,RIGHT),'not exact target pair')
     counts['target']+=1
    else:
     req(reversible(n,m),'unapproved other nonreversible difference')
     counts['reversible']+=1
 req(counts['target']==sum(refs0.values()),'target tokens not fully covered')
 return {'status':'NAME_PRESENTATION_EXPLAINED_DIAGNOSTIC_ONLY','original_raw_gate':'HOLD','raw_exact':left==right,'changed_rows':rows,'target_tokens':counts['target'],'reversible_tokens':counts['reversible'],'target_shifts':len(a),'target_change_refs':refs0,'target_seconds':sum(sec(x['duration']) for x in a)}

def compare_game(root,g):
 from encoding_gate import one
 from shift_diagnostic import verify
 from fehervary_html_controls import url
 d=root/str(g);a=root/'replay'/f'{g}-archived-json';b=root/'replay'/f'{g}-html-derived'
 load=lambda p:json.loads(p.read_bytes())
 p=load(d/'pbp.json');s=load(d/'fast-shift-source.json');derived=load(d/'derived-shifts.json')
 side='home' if p['homeTeam']['id']==TEAM else 'away'
 req(p[side+'Team']['id']==TEAM,'target side')
 _,html,err=verify(d,side,url(g,side));req(not err,'HTML receipt failure')
 strict=one(root,g)
 req(strict['original_raw_gate']=='HOLD' and strict['status']=='HOLD','raw strict gate not retained')
 for k in ('baseline_raw_exact','baseline_lineage_exact','baseline_events_exact','html_lineage_exact','html_features_exact','html_events_exact'):req(strict[k],k)
 diag=targeted_control(load(a/'fast-raw.json'),load(b/'fast-raw.json'),p,s,derived,html,g)
 req(diag['reversible_tokens']==0 and diag['target_tokens']==2*diag['target_shifts'],'cannot explain all differences by fixed target')
 req(len(strict['violations'])==diag['target_tokens'] and all(x.get('playerId')==PID and x.get('reason')=='not reversible UTF-8 misdecoding' for x in strict['violations']),'unexpected strict violation')
 req(strict['max_abs_xg_error']==0.0,'xG mismatch')
 return {'id':g,'match':p['awayTeam']['abbrev']+'@'+p['homeTeam']['abbrev'],'status':diag['status'],'strict':strict,'diagnostic':diag,'html_side':side,'html_sha256':sha(html)}
def comparison(root):
 report={'scope':SCOPE,'production_approved':False,'accepted_new_snapshots':0,'original_gate_unchanged':True,'games':[]}
 for g in (2026020093,2026020121,2026020144):
  try:report['games'].append(compare_game(root,g))
  except Exception as e:report['games'].append({'id':g,'status':'HOLD','reason':str(e)})
 return report
if __name__=='__main__':print(json.dumps(comparison(P(sys.argv[1])),ensure_ascii=False,indent=2,sort_keys=True))
