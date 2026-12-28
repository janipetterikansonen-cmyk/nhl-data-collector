"""Immutable historical research-only campaign manifest."""
import base64,zlib,json,pathlib,hashlib,collections
P=pathlib.Path
HERE=P(__file__).resolve().parent
PIN="0430e1f612ee0fc23e0d415dd5cfb9a7ff8f199c684136c5041aba07e82d1d08"
PACKPIN="7e0602f22ea2966c15793e4e4b9ee8a533bde8bd41d06ef724105668e8f43994"
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def req(v,m):
    if not v:raise ValueError(m)
def manifest():
    p=(HERE/"campaign.zlib.b64").read_bytes()
    req(sha(p)==PACKPIN,"packed manifest hash")
    b=zlib.decompress(base64.b64decode(p.strip(),validate=True))
    req(sha(b)==PIN,"manifest hash")
    x=json.loads(b);req(canon(x)==b,"canonical manifest")
    req(x["scope"]=="TEST_ONLY_SOURCE_SNAPSHOT_CAMPAIGN" and x["production_approved"] is False and x["real_locks"]==0 and x["concurrency"]==1 and x["max_batch"]==25,"campaign scope")
    ids=x["pilot_ids"];batches=x["batches"];targets=x["targets"]
    req(len(ids)==19 and len(batches)==19 and [len(a) for a in batches]==[25]*18+[24],"batch partition")
    full=ids+[i for a in batches for i in a]
    req(len(full)==len(set(full))==493 and set(map(str,full))==set(targets),"target partition")
    req(sum(len(r["windows"]) for r in targets.values())==960,"window coverage")
    for n,r in targets.items():
        req(str(r["id"])==n and r["official_receipt"]["id"]==r["id"],"target identity")
        req(set(r["official_totals"])=={r["home"],r["away"]} and r["goal_match"] is True,"target teams")
    return x
if __name__=="__main__":
    import sys
    p=P(sys.argv[1]);req(not p.exists(),"manifest destination exists")
    p.write_bytes(canon(manifest()))
    print("493 unique; 19 pilot; 474 remaining; 19 sequential batches")
