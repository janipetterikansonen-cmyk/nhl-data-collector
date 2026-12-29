"""One fixed read-only source diagnostic, never a collector or acceptance adapter."""
import pathlib as pl, json, zipfile, hashlib, subprocess, datetime as dt, email.utils, sys, re, unicodedata, collections, html.parser
P=pl.Path
SAMPLE={
2026020152:('control','69ff6824259777cd0c5bb2cf6ddaa25dc088cd09bb50098b03553157f7b79d5e'),
2026020153:('control','723f15e8473e4d5bbdd6238fe28f955a4b4e6d37ffdceb1feac2a1b98c518c7b'),
2026020154:('hold','926e4ad945225ff3506c930f5a8a3f5b131e5002a951eb8ebd6f94461853ac60'),
2026020155:('hold','5763c2a9dac49e2cabdaa80c815ae4fee1f35711d48ea8f1f4ea36751d3cf507'),
2026020156:('untouched','423ee2bf00cb16f1be2b865476877a6f5423a7eff66518d99a085932d7bfca97'),
2026020357:('untouched','6bba8e9de7eb54af02c433547caf60709c181d10526aa7c6f323a928f158b27c')}
ARCHIVES=('34dd48069cfc5fb14e3a64645e049f233b2e1bacd3156261e4d2e92d2f361eab','b5078ba44f0b33dd55643b6c63c7f18a8c6dd296d9c7f8deb1c4584a69459582')
def sha(b):return hashlib.sha256(b).hexdigest()
def require(test,msg):
    if not test:raise ValueError(msg)
def write(p,v):p.write_text(json.dumps(v,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
def read(p):return json.loads(p.read_bytes())
def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def urls(g,kind):
    d={}
    if kind=='untouched':d['pbp']=f'https://api-web.nhle.com/v1/gamecenter/{g}/play-by-play'
    if kind!='control':d['shift']=f'https://api.nhle.com/stats/rest/en/shiftcharts?cayenneExp=gameId={g}'
    for key,side in [('home','H'),('away','V')]:d[key]=f'https://www.nhl.com/scores/htmlreports/20262027/T{side}{str(g)[4:]}.HTM'
    return d
def archive(path,digest):
    require(sha(path.read_bytes())==digest,'archive SHA')
    z=zipfile.ZipFile(path); names=[n for n in z.namelist() if not n.endswith('/')]
    require(z.testzip() is None and len(names)==len(set(names)),'ZIP CRC/duplicates')
    m=dict((n,h) for h,n in (x.split('  ',1) for x in z.read('SHA256SUMS').decode().splitlines()))
    require(set(m)==set(names)-{'SHA256SUMS'} and all(sha(z.read(n))==h for n,h in m.items()),'archive members')
    return z
def prepare(a,b,out):
    require(not out.exists(),'already exists');out.mkdir()
    with archive(a,ARCHIVES[0]) as z,archive(b,ARCHIVES[1]) as w:
      for g,(kind,pin) in SAMPLE.items():
        d=out/str(g);d.mkdir()
        if kind!='untouched':
          src=w if g==2026020155 else z
          raw=src.read(f'{g}/official-before.json');require(sha(raw)==pin,'archived PBP pin')
          (d/'archived-pbp.raw').write_bytes(raw)
          if kind=='control':
            require(read_archive_status(src,g)=='RESEARCH_SOURCE_SNAPSHOT_VERIFIED','control not accepted')
            (d/'archived-shift.raw').write_bytes(src.read(f'{g}/fast-shift-source.json'))
def read_archive_status(z,g):return json.loads(z.read(f'{g}/snapshot-verification.json'))['status']
def fetch(d,k,url):
    raw=d/(k+'.raw'); hdr=d/(k+'.headers');a=now()
    p=subprocess.run(['curl','--silent','--show-error','--proto','=https','--max-redirs','0','--connect-timeout','15','--max-time','45','--max-filesize','8388608','-D',str(hdr),'-o',str(raw),'--write-out','%{http_code}\t%{url_effective}','-H','Cache-Control: no-cache','-H','User-Agent: FastFuture200-SourceDiagnostic/1',url],capture_output=True,text=True)
    b=now()
    if not raw.exists():raw.write_bytes(b'')
    if not hdr.exists():hdr.write_bytes(b'')
    h={}
    # last response header block, not proxy CONNECT response
    for line in hdr.read_bytes().decode('iso-8859-1').splitlines():
        if line.startswith('HTTP/'):h={}
        elif ':' in line:
            key,val=line.split(':',1);h.setdefault(key.lower(),[]).append(val.strip())
    status,_,actual=p.stdout.partition('\t')
    r={'url':url,'response_url':actual,'status':int(status) if status.isdigit() else 0,'curl_rc':p.returncode,'started_at':a,'fetched_at':b,'http_date':h.get('date',[None])[-1],'http_age':h.get('age',[None])[-1],'duplicate_date_or_age':any(len(h.get(x,[]))>1 for x in ['date','age']),'bytes':raw.stat().st_size,'sha256':sha(raw.read_bytes()),'headers_sha256':sha(hdr.read_bytes()),'error':p.stderr.strip()}
    write(d/(k+'.receipt.json'),r); print(d.name,k,r['status'],r['bytes'],'Age',r['http_age'],flush=True)
def verify(d,k,url):
    r=read(d/(k+'.receipt.json')); b=(d/(k+'.raw')).read_bytes()
    require(r['url']==url and r['sha256']==sha(b) and r['bytes']==len(b) and r['headers_sha256']==sha((d/(k+'.headers')).read_bytes()),'receipt/raw integrity')
    reasons=[]
    if r['curl_rc']!=0 or r['status']!=200 or r['response_url']!=url:reasons.append('transport/status/url')
    try:
        a=dt.datetime.fromisoformat(r['started_at']);z=dt.datetime.fromisoformat(r['fetched_at']);h=email.utils.parsedate_to_datetime(r['http_date'])
        require(a<=z and z-a<=dt.timedelta(minutes=3) and a-dt.timedelta(minutes=15)<=h<=z+dt.timedelta(seconds=5),'date window')
    except Exception:reasons.append('date/clock')
    age=r['http_age']
    if r['duplicate_date_or_age'] or (age is not None and (not age.isdigit() or int(age)>900)):reasons.append('age/duplicate header')
    return r,b,reasons
def norm(s):return ''.join(c for c in unicodedata.normalize('NFKD',s.upper()) if c.isalnum())
def sec(s):
    m,s=map(int,s.split(':'));require(s<60,'seconds');return m*60+s
class Table(html.parser.HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.stack=[];self.rows=[];self.all=[]
    def handle_starttag(self,tag,attrs):
        if tag=='tr':self.stack.append([[],None])
        elif tag in ('td','th') and self.stack:self.stack[-1][1]=[]
    def handle_data(self,data):
        self.all.append(data)
        if self.stack and self.stack[-1][1] is not None:self.stack[-1][1].append(data)
    def handle_endtag(self,tag):
        if tag in ('td','th') and self.stack and self.stack[-1][1] is not None:
            row=self.stack[-1];row[0].append(' '.join(''.join(row[1]).split()));row[1]=None
        elif tag=='tr' and self.stack:
            row=self.stack.pop()
            if row[0]:self.rows.append(row[0])
SHIFT=re.compile(r'^\s*(\d+)\s+(\d+|OT)\s+(\d+:\d\d)\s*/\s*(\d+:\d\d)\s+(\d+:\d\d)\s*/\s*(\d+:\d\d)\s+(\d+:\d\d)(?:\s+.*)?$',re.I)
PLAYER=re.compile(r'^\s*(\d{1,2})\s+([^,]+),\s*(.+?)\s*$')
def html_shifts(raw,p,side,g):
    t=Table();t.feed(raw.decode('utf-8',errors='replace'));whole=' '.join(t.all);w=norm(whole)
    require('TOISHIFTREPORT' in w and ('GAME'+str(g)[-4:]) in w and 'FINAL' in w,'not official final report')
    date=dt.date.fromisoformat(p['gameDate']);require(norm(date.strftime('%B')+' '+str(date.day)+', '+str(date.year)) in w,'game date mismatch')
    for s in ('homeTeam','awayTeam'):
        e=p[s];require(norm(e['placeName']['default']+' '+e['commonName']['default']) in w,'team header mismatch')
    team=p[side+'Team']['id'];roster=collections.defaultdict(list)
    for x in p['rosterSpots']:
        if x['teamId']==team:roster[x['sweaterNumber']].append(x)
    player=None;rows=[];other=0;bad=[];matched=set()
    for cells in t.rows:
        line=' '.join(cells).strip()
        m=PLAYER.fullmatch(line)
        if m:
            number,last,first=m.groups();matches=[x for x in roster[int(number)] if norm(last)==norm(x['lastName']['default']) and norm(first)==norm(x['firstName']['default'])]
            player=matches[0]['playerId'] if len(matches)==1 else None
            if player:matched.add(player)
            continue
        m=SHIFT.fullmatch(line)
        if not m:continue
        n,per,start,left1,end,left2,dur=m.groups()
        if per not in ('1','2','3'):other+=1;continue
        try:
            a,b,l1,l2,d=map(sec,(start,end,left1,left2,dur))
            require(player is not None and 0<=a<=b<=1200 and b-a==d and l1==1200-a and l2==1200-b,'unmapped player or invalid clock')
            if d>0:rows.append((team,player,int(per),a,b,d))
        except Exception as e:bad.append(str(e))
    require(rows and not bad and {r[2] for r in rows}=={1,2,3} and len(matched)>=12,f'HTML coverage rows={len(rows)} mapped={len(matched)} bad={len(bad)}')
    return collections.Counter(rows),{'positive_regulation_shifts':len(rows),'mapped_players':len(matched),'nonreg_rows':other}
def api_shifts(raw,g,p):
    x=json.loads(raw);data=x['data'];require(isinstance(data,list) and x['total']==len(data),'API shape/count')
    teamids={p[s]['id'] for s in ('homeTeam','awayTeam')};players={(v['teamId'],v['playerId']) for v in p['rosterSpots']}; rows=[]
    for r in data:
        require(r['gameId']==g and r['teamId'] in teamids,'API game/team identity')
        if r['typeCode']!=517 or r['detailCode']!=0 or r['period'] not in (1,2,3) or r['duration'] is None:continue
        a,b,d=map(sec,(r['startTime'],r['endTime'],r['duration']))
        require((r['teamId'],r['playerId']) in players and 0<=a<=b<=1200 and b-a==d,'API player/clock')
        if d>0:rows.append((r['teamId'],r['playerId'],r['period'],a,b,d))
    return collections.Counter(rows),len(data)
def analyse(out):
    report={'scope':'TEST_ONLY_SOURCE_DIAGNOSTIC','production_approved':False,'accepted_new_snapshots':0,'real_locks':0,'odds_papi_credits':0,'games':[],'requests':0}
    for g,(kind,pin) in SAMPLE.items():
        d=out/str(g);rec={'id':g,'group':kind,'http':{},'errors':[]};bodies={}
        for k,url in urls(g,kind).items():
            r,b,err=verify(d,k,url);bodies[k]=(b,err);rec['http'][k]={**r,'freshness_errors':err};report['requests']+=1
        raw=(d/'archived-pbp.raw').read_bytes() if kind!='untouched' else bodies['pbp'][0]
        if sha(raw)!=pin or (kind=='untouched' and bodies['pbp'][1]):
            rec['errors'].append('PBP not pinned or freshness failure');report['games'].append(rec);continue
        p=json.loads(raw);require(p['id']==g,'PBP id');rec['match']=p['awayTeam']['abbrev']+'@'+p['homeTeam']['abbrev'];rec['date']=p['gameDate'];rec['pbp_sha256']=sha(raw)
        api=None
        try:
            raw=(d/'archived-shift.raw').read_bytes() if kind=='control' else bodies['shift'][0]
            api,n=api_shifts(raw,g,p);rec['api_rows']=n;rec['api_positive_regulation_shifts']=sum(api.values())
            rec['api_fresh_or_archived']=kind=='control' or not bodies['shift'][1]
        except Exception as e:rec['errors'].append('API: '+str(e))
        combined=collections.Counter();ok=True
        for side in ('home','away'):
            try:
                raw,err=bodies[side];require(not err,'HTTP '+','.join(err))
                rows,stats=html_shifts(raw,p,side,g);combined+=rows;rec[side+'_html']=stats
            except Exception as e:ok=False;rec['errors'].append(side+' HTML: '+str(e))
        if ok and api is not None and api and rec['api_fresh_or_archived']:
            rec['comparison']={'exact':api==combined,'api_only':sum((api-combined).values()),'html_only':sum((combined-api).values())}
        else:rec['comparison']=None
        report['games'].append(rec)
    require(report['requests']==18,'request budget')
    return report
if __name__=='__main__':
    cmd=sys.argv[1]
    if cmd=='collect':
        a,b,out=map(P,sys.argv[2:]);prepare(a,b,out)
        for g,(kind,_) in SAMPLE.items():
            for k,url in urls(g,kind).items():fetch(out/str(g),k,url)
        write(out/'diagnostic-report.json',analyse(out))
    elif cmd=='analyse':print(json.dumps(analyse(P(sys.argv[2])),ensure_ascii=False,sort_keys=True,indent=2))
    else:raise SystemExit('invalid command')
