"""TEST_ONLY public read-only source acquisition. Exact scope fixed by old archive."""
import argparse,concurrent.futures,hashlib,json,sys,zipfile,io,time
from pathlib import Path
from email.utils import parsedate_to_datetime
from datetime import datetime,timezone
from urllib.request import Request,urlopen
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/('xg-v11' if (HERE.parent/'xg-v11').exists() else 'v11')))
from audit41 import pinned
from detector import checked_bytes,nhl_payload,require,sha

def get(url):
    req=Request(url,headers={'User-Agent':'NHL research source audit TEST_ONLY','Accept-Encoding':'identity'})
    with urlopen(req,timeout=35) as f:
        status=f.status;body=f.read();h=f.headers
        require(f.geturl()==url and status==200,'SOURCE_URL_STATUS')
        stamp=parsedate_to_datetime(h['Date']).astimezone(timezone.utc).isoformat()
        r=dict(url=url,status=status,utc=stamp,bytes=len(body),sha256=sha(body),http_date=h['Date'],last_modified=h.get('Last-Modified'),etag=h.get('ETag'),age=h.get('Age'),content_type=h.get('Content-Type'))
        checked_bytes(body,r);return body,r
def collect(old,out):
    with pinned(old) as z:
        a=json.loads(z.read('fresh/audit-detail.json'));games=sorted(x['game'] for x in a)
    require(len(games)==len(set(games))==41,'SCOPE')
    out.mkdir(exist_ok=False)
    b,r=get('https://peter-tanner.com/moneypuck/downloads/shots_2026.zip')
    with zipfile.ZipFile(io.BytesIO(b)) as z:require(z.testzip() is None and len(z.namelist())==1,'MP_ZIP')
    (out/'shots_2026.zip').write_bytes(b);(out/'mp-receipt.json').write_text(json.dumps(r,indent=2)+'\n')
    print('MP',r,flush=True)
    tasks=[(g,k) for g in games for k in ('landing','play-by-play')]
    def job(t):
        g,k=t;url=f'https://api-web.nhle.com/v1/gamecenter/{g}/{k}'
        for n in range(2):
            try:
                b,r=get(url);r.update(game=g,kind=k);nhl_payload(b,r)
                (out/f'{g}-{k}.json').write_bytes(b)
                return r,None
            except Exception as e:
                if n==0:time.sleep(1)
                else:return None,dict(game=g,kind=k,error=f'{type(e).__name__}: {e}')
    receipts=[];errors=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for i,(r,e) in enumerate(pool.map(job,tasks),1):
            if r:receipts.append(r)
            else:errors.append(e)
            if i%12==0 or i==len(tasks):print('NHL',i,len(tasks),'errors',len(errors),flush=True)
    (out/'receipts.json').write_text(json.dumps(receipts,indent=2)+'\n')
    (out/'errors.json').write_text(json.dumps(errors,indent=2)+'\n')
    print('END receipts',len(receipts),'errors',errors,flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--old',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();collect(a.old,a.out)
