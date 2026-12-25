"""One isolated archival research run. Never writes repo, never uses OddsPapi."""
import argparse, csv, datetime, decimal, hashlib, io, json, os, pathlib, time, urllib.error, urllib.request, zipfile
from collections import Counter, defaultdict
from decimal import Decimal
HERE=pathlib.Path(__file__).parent
TYPE={'shot-on-goal':'SHOT','missed-shot':'MISS','goal':'GOAL'}
TYPES=set(TYPE.values())
TEAM={'NJ':'NJD','SJ':'SJS','LA':'LAK','TB':'TBL','MON':'MTL'}
def norm(x):return TEAM.get(x,x)
def sha(b): return hashlib.sha256(b).hexdigest()
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def exactint(x):
 v=Decimal(str(x)); assert v.is_finite() and v==v.to_integral_value(), f'noninteger: {x}';return int(v)
def posdec(x):
 v=Decimal(str(x));assert v.is_finite(),'nonfinite';return v
def ident(period,team,seconds,player,x,y):
 p=exactint(period);s=exactint(seconds);i=exactint(player)
 assert p in (1,2,3) and team and 0<=s<=1200 and i>0,'invalid identity'
 return (p,norm(team),s,i,posdec(x),posdec(y))
def gameid(s):
 n=exactint(s)
 return n+2026*1000000 if n<1000000 else n
def read_mp(raw, targets):
 out=defaultdict(list)
 with zipfile.ZipFile(io.BytesIO(raw)) as z:
  names=[n for n in z.namelist() if n.rsplit('/',1)[-1]=='shots_2026.csv']
  assert len(names)==1
  with z.open(names[0]) as f:
   reader=csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig',newline=''))
   required={'game_id','period','teamCode','event','time','shooterPlayerId','xCord','yCord','xGoal','shotID','goal'}
   assert required.issubset(reader.fieldnames),f'missing columns {required-set(reader.fieldnames or [])}'
   for row in reader:
    g=gameid(row['game_id'])
    if g in targets:
     out[g].append(row)
 return out
def nhl_events(pb,target):
 assert exactint(pb['id'])==target['id'] and pb['gameState']=='OFF' and exactint(pb['gameType'])==2,'game not OFF regular season'
 assert norm(pb['homeTeam']['abbrev'])==target['home'] and norm(pb['awayTeam']['abbrev'])==target['away'],'team mismatch'
 teams={pb[k]['id']:norm(pb[k]['abbrev']) for k in ('homeTeam','awayTeam')}
 data=[];errs=[]
 for p in pb['plays']:
  typ=TYPE.get(p.get('typeDescKey'))
  if typ is None:continue
  period=p['periodDescriptor']
  if period['periodType']!='REG':continue
  try:
   d=p['details'];m,s=map(int,p['timeInPeriod'].split(':'));assert 0<=s<60
   k=ident(period['number'],teams[d['eventOwnerTeamId']],60*m+s,d.get('shootingPlayerId',d.get('scoringPlayerId')),d['xCoord'],d['yCoord'])
   data.append((k,typ,exactint(p['eventId']),None))
  except Exception as e:errs.append(f"event {p.get('eventId')}: {type(e).__name__} {e}")
 return data,errs
def mp_events(rows,target):
 data=[];errs=[]
 for r in rows:
  try:
   p=exactint(r['period'])
   if p not in (1,2,3):continue
   typ=r['event'];assert typ in TYPES,'unknown shot class'
   assert exactint(r['goal'])==int(typ=='GOAL'),'goal flag inconsistent'
   assert norm(r['teamCode']) in (target['home'],target['away']),'unexpected team'
   # Fixed source convention: seconds elapsed since game start; no best-fitting time-mode search.
   k=ident(p,r['teamCode'],exactint(r['time'])-(p-1)*1200,r['shooterPlayerId'],r['xCord'],r['yCord'])
   val=posdec(r['xGoal']);assert Decimal(0)<=val<=Decimal(1),'invalid xG'
   sid=exactint(r['shotID']);assert sid>0,'invalid shot ID'
   data.append((k,typ,sid,val))
  except Exception as e:errs.append(f"shot {r.get('shotID')}: {type(e).__name__} {e}")
 return data,errs
def serial(k):return [str(x) for x in k]
def audit(target,rows,pbp):
 n,ne=nhl_events(pbp,target);m,me=mp_events(rows,target)
 def group(events):
  d=defaultdict(list)
  for k,typ,sid,v in events:d[k].append((typ,sid,v))
  return d
 a,b=group(n),group(m);common=set(a)&set(b)
 nd=sum(len(xs)-1 for xs in a.values());md=sum(len(xs)-1 for xs in b.values())
 ni=len(n)-len(set(z[2] for z in n));mi=len(m)-len(set(z[2] for z in m))
 onlyn=sorted(set(a)-set(b));onlym=sorted(set(b)-set(a));changes=[];other=[]
 for k in sorted(common):
  if len(a[k])==len(b[k])==1:
   nt,ns,_=a[k][0];mt,ms,v=b[k][0]
   if nt!=mt:
    d={'identity':serial(k),'nhl_type':nt,'mp_type':mt,'nhl_id':ns,'mp_id':ms,'xg':str(v)}
    (changes if {nt,mt}=={'SHOT','MISS'} else other).append(d)
 goals=lambda e:Counter((k[0],k[1]) for k,t,_,_ in e if t=='GOAL')
 count=lambda e:Counter((k[0],k[1]) for k,t,_,_ in e)
 gmatch=goals(n)==goals(m)
 unblocked=count(n)==count(m)
 xg={t:sum((v for k,_,_,v in m if k[1]==t),Decimal(0)) for t in (target['home'],target['away'])}
 teams_present={k[1] for k,_,_,_ in n}=={target['home'],target['away']}=={k[1] for k,_,_,_ in m}
 passed=bool(n and m and common and teams_present and gmatch and unblocked and not any([ne,me,nd,md,ni,mi,onlyn,onlym,other]))
 return {'id':target['id'],'home':target['home'],'away':target['away'],'nhl_events':len(n),'mp_events':len(m),'matched_unique':len(common),'nhl_duplicate_keys':nd,'mp_duplicate_keys':md,'nhl_duplicate_ids':ni,'mp_duplicate_ids':mi,'nhl_errors':ne,'mp_errors':me,'only_nhl':[serial(k) for k in onlyn],'only_mp':[serial(k) for k in onlym],'other_changes':other,'shot_miss_changes':changes,'regulation_goals_match':gmatch,'regulation_attempts_match':unblocked,'team_xg':{t:str(v) for t,v in xg.items()},'status':'SHADOW_ELIGIBLE_CLASSIFICATION_ONLY' if passed and changes else 'SHADOW_ELIGIBLE_EXACT' if passed else 'HOLD','production_approved':False}
def fetch(url):
 for attempt in range(3):
  try:
   req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 (NHL-research-audit)'})
   with urllib.request.urlopen(req,timeout=45) as res: return res.read(),now()
  except (urllib.error.URLError,TimeoutError) as e:
   if isinstance(e,urllib.error.HTTPError) and e.code not in (429,500,502,503,504):raise
   if attempt==2:raise
   time.sleep(3*(2**attempt))
def main():
 ap=argparse.ArgumentParser()
 ap.add_argument('--out',required=True,type=pathlib.Path);ap.add_argument('--offline',action='store_true');args=ap.parse_args()
 out=args.out;out.mkdir(parents=True,exist_ok=True)
 targets_raw=(HERE/'targets.json').read_bytes();t=json.loads(targets_raw);targets={x['id']:x for x in t['targets']}
 assert len(targets)==59 and len(t['targets'])==59 and t['protocol']=='XG60-REPLAY59-RESEARCH-v1'
 assert t['source_url']=='https://peter-tanner.com/moneypuck/downloads/shots_2026.zip'
 source=out/'shots_2026.zip'
 if not args.offline:
  raw,ts=fetch(t['source_url']);source.write_bytes(raw)
  (out/'source_receipt.json').write_text(json.dumps({'source_url':t['source_url'],'fetched_at':ts,'sha256':sha(raw),'bytes':len(raw)},indent=2)+'\n')
 raw=source.read_bytes();receipt=json.loads((out/'source_receipt.json').read_text())
 assert receipt['sha256']==sha(raw) and receipt['bytes']==len(raw)
 grouped=read_mp(raw,targets)
 pbdir=out/'pbp';pbdir.mkdir(exist_ok=True)
 got=[];pb_receipts=[]
 for gid,target in sorted(targets.items()):
  f=pbdir/f'{gid}.json';rp=pbdir/f'{gid}.receipt.json'
  try:
   url=f'https://api-web.nhle.com/v1/gamecenter/{gid}/play-by-play'
   if not args.offline:
    time.sleep(0.35)
    b,tm=fetch(url);f.write_bytes(b);rp.write_text(json.dumps({'id':gid,'url':url,'fetched_at':tm,'sha256':sha(b),'bytes':len(b)},indent=2)+'\n')
   b=f.read_bytes();r=json.loads(rp.read_text())
   assert r['sha256']==sha(b) and r['bytes']==len(b) and r['id']==gid and r['url']==url
   pb_receipts.append(r)
   a=audit(target,grouped[gid],json.loads(b));a['official_sha256']=r['sha256']
  except Exception as e:
   a={'id':gid,'status':'HOLD_FETCH_OR_SCHEMA','error':f'{type(e).__name__}: {e}','production_approved':False}
  got.append(a);print(gid,a['status'],flush=True)
 assert {r['id'] for r in got}==set(targets)
 report={'protocol':t['protocol'],'production_approved':False,'target_sha256':sha(targets_raw),'source_sha256':sha(raw),'same_as_24_dec':sha(raw)==t['reference_source_sha256'],'source_receipt':receipt,'counts':dict(Counter(a['status'] for a in got)),'records':got,'official_receipts':pb_receipts}
 (out/'report.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
 print('COUNTS',report['counts'],'SOURCE',report['source_sha256'],'SAME_AS_24_DEC',report['same_as_24_dec'],flush=True)
if __name__=='__main__':main()
