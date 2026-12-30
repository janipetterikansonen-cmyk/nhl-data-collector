"""Read-only game-bound HTML heading/clock diagnostic; never aliases or derives xG."""
import pathlib as P0, json,datetime,collections as C,sys
import fehervary_comparison as fc
from shift_diagnostic import verify,Table,PLAYER,SHIFT,norm,sec
from reg_remaining_controls import SAMPLE,TARGETS,source_pins,url
P=P0.Path;req=fc.req
def headings(body,p,side,g,entry):
 t=Table();t.feed(body.decode('utf-8',errors='strict'));w=norm(' '.join(t.all))
 dt=datetime.date.fromisoformat(p['gameDate']);team=p[side+'Team'];other=p[('away' if side=='home' else 'home')+'Team']
 full=lambda x:x['placeName']['default']+' '+x['commonName']['default']
 req('TOISHIFTREPORT' in w and 'GAME'+str(g)[-4:] in w and 'FINAL' in w and norm(dt.strftime('%B')+' '+str(dt.day)+', '+str(dt.year)) in w and all(norm(full(x)) in w for x in (team,other)),'HTML identity')
 req([norm(r[0]) for r in t.rows if len(r)==1 and norm(r[0]) in {norm(full(team)),norm(full(other))}]==[norm(full(team))],'HTML side')
 roster=C.defaultdict(list)
 for r in p['rosterSpots']:
  if r['teamId']==team['id']:roster[r['sweaterNumber']].append(r)
 seen=[];rows=[];active=False;unknown=[]
 for cells in t.rows:
  line=' '.join(cells).strip();m=PLAYER.fullmatch(line)
  if m:
   num,last,first=m.groups();j=int(num);matches=roster[j]
   strict=[r for r in matches if norm(r['lastName']['default'])==norm(last) and norm(r['firstName']['default'])==norm(first)]
   if len(strict)!=1:
    unknown.append({'heading':f'{num} {last}, {first}','jersey':j,'roster_candidates':[{'playerId':r['playerId'],'first':r['firstName'],'last':r['lastName']} for r in matches]})
   active=entry is not None and j==entry['jersey']
   if active:
    req(len(matches)==1 and matches[0]['playerId']==entry['playerId'],'exact unique target jersey ID')
    seed=matches[0];seen.append({'heading':f'{num} {last}, {first}','strict_heading_match':len(strict)==1,'teamId':team['id'],'playerId':seed['playerId'],'jersey':j,'firstName':seed['firstName'],'lastName':seed['lastName']})
   continue
  if active and (m:=SHIFT.fullmatch(line)):
   n,per,start,left1,end,left2,dur=m.groups();req(per in ('1','2','3'),'nonreg row')
   a,b,l1,l2,d=map(sec,(start,end,left1,left2,dur));req(0<=a<b<=1200 and b-a==d and l1==1200-a and l2==1200-b,'target shift clocks')
   rows.append((int(n),int(per),a,b,d))
 if entry is not None:req(len(seen)==1,'target heading absent/duplicate')
 return seen,rows,unknown
def build(root):
 out={'scope':'TEST_ONLY','production_approved':False,'original_gate_unchanged':True,'nhl_calls':0,'games':[]}
 for g in SAMPLE:
  rec={'id':g,'status':'HOLD'}
  try:
   e=source_pins(root,g);d=root/str(g);p=json.loads((d/'pbp.json').read_bytes());s=json.loads((d/'fast-shift-source.json').read_bytes());pid=e['playerId']
   baseline=[(x['shiftNumber'],x['period'],fc.sec(x['startTime']),fc.sec(x['endTime']),fc.sec(x['duration'])) for x in s['data'] if x['typeCode']==517 and x['playerId']==pid]
   req(baseline and all(x['gameId']==g and x['teamId']==e['teamId'] for x in s['data'] if x['typeCode']==517 and x['playerId']==pid),'source identity')
   proof=[];unknown=[];n=0
   for side in ('home','away'):
    rc,body,err=verify(d,side,url(g,side));req(not err,'source receipt')
    target=e if p[side+'Team']['id']==e['teamId'] else None
    h,rows,bad=headings(body,p,side,g,target)
    for x in bad:x.update(side=side,html_sha256=fc.sha(body))
    unknown+=bad
    if target:
     req(rows==baseline,'target exact ordered shift clock mismatch')
     n=len(rows);proof=[dict(h[0],side=side,html_sha256=fc.sha(body),shift_rows=n)]
   req(len(proof)==1 and n>0,'target proof')
   rec.update(status='TARGET_CLOCK_EXACT_DIAGNOSTIC_ONLY',target=proof[0],unmapped_headings=unknown)
  except Exception as e:rec['reason']=str(e)
  out['games'].append(rec)
 return out
if __name__=='__main__':print(json.dumps(build(P(sys.argv[1])),indent=2,ensure_ascii=False,sort_keys=True))
