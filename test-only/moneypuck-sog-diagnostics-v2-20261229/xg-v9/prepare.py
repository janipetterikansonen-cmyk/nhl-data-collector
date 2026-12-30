"""Extract only SHA-pinned archived inputs to a new scratch directory."""
import argparse,io,json,zipfile
from pathlib import Path
from email.utils import parsedate_to_datetime
from realign import require,checked_bytes
from detector import sha
OLD='ad3d1a01a4199848af79996fab22537b4a7e7824542416c540cfedfc75258fc8'
NEW='1b9efffa9b744103d12b9bd22dbbcaafac16b7fa99c2b7535f7f7adea02213b9'
NINE={2026020445,2026020447,2026020450,2026020451,2026020458,2026020459,2026020528,2026020540,2026020542}
def normal(r,nhl=False):
    stamp=r.get('utc') or r.get('retrieved_utc') or parsedate_to_datetime(r.get('date') or r['http_date']).isoformat()
    return dict(sha256=r['sha256'],bytes=r['bytes'],status=r.get('status',r.get('http_status')),utc=stamp,url=r['url'],**({'game':r['game'],'kind':r['kind']} if nhl else {}))
def run(old,new,out):
    inputs=[]
    for name,p,h in [('before',old,OLD),('after',new,NEW)]:
        raw=p.read_bytes();require(sha(raw)==h,'ARCHIVE_SHA')
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            require(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'ARCHIVE_CRC')
            pre='fresh/' if name=='before' else ''
            if name=='before':
                mp=json.loads(z.read(pre+'mp-receipt.json'));mp['status']=200 # compatibility for archived successful ZIP, not fresh HTTP observation
                nhl=json.loads(z.read(pre+'nhl-receipts.json'))
            else:
                r=json.loads(z.read('source-receipts.json'));mp=r['moneypuck'];nhl=r['nhl']
            m=normal(mp);blob=checked_bytes(z.read(pre+'shots_2026.zip'),m);by={}
            for r in nhl:
                if r['game'] not in NINE:continue
                rr=normal(r,True);gid,kind=rr['game'],rr['kind'];require(kind in ('landing','play-by-play') and (gid,kind) not in by,'NHL_RECEIPT')
                by[gid,kind]=(rr,checked_bytes(z.read(f'{pre}{gid}-{kind}.json'),rr))
            require(set(by)=={(g,k) for g in NINE for k in ('landing','play-by-play')},'NINE_INPUTS')
            inputs.append((name,m,blob,by))
    out.mkdir(exist_ok=False)
    for name,m,blob,by in inputs:
        (out/(name+'.zip')).write_bytes(blob);(out/(name+'.json')).write_text(json.dumps(m))
        q=out/name;q.mkdir()
        (q/'receipts.json').write_text(json.dumps([r for r,_ in by.values()]))
        for (g,k),(_,data) in by.items():(q/f'{g}-{k}.json').write_bytes(data)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--old',type=Path,required=True);p.add_argument('--new',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();run(a.old,a.new,a.out)
