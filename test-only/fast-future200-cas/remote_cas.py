"""One-shot isolated TEST_ONLY GitHub CAS transport rehearsal.
Never accepts real game IDs, never writes main, never uses odds or production data.
"""
import base64, concurrent.futures, datetime as dt, email.utils, hashlib, json, os, pathlib, re, sys, urllib.error, urllib.parse, urllib.request

REPO="janipetterikansonen-cmyk/nhl-data-collector"
BRANCH="test-only/xg-replay59-20261225"
PATH="test-only/fast-future200-cas/ledger-stage3-20261225.json"
STUDY="NHL-FAST-XG30-FUTURE-200-v1"
ZERO="0"*64
MIN_ID=9_900_000_000
CAP=200
UTC=dt.timezone.utc

def require(cond, msg):
    if not cond: raise ValueError(msg)
def canon(obj):return json.dumps(obj,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def sha(raw):return hashlib.sha256(raw).hexdigest()
def instant(s):
    t=dt.datetime.fromisoformat(s.replace("Z","+00:00"));require(t.tzinfo is not None,"naive time");return t.astimezone(UTC)
def date_header(s):
    require(bool(s),"GitHub HTTP Date missing")
    t=email.utils.parsedate_to_datetime(s);require(t.tzinfo is not None,"naive HTTP Date");return t.astimezone(UTC)
def deadline_ok(publication, earliest):
    return instant(publication)<=instant(earliest)-dt.timedelta(minutes=60)
def make_row(i,prev,who):
    require(type(i) is int and i>=MIN_ID,"synthetic ID only")
    e={"id":i,"scope":"TEST_ONLY","actor":who,"previous":prev}
    return dict(e,hash=sha(canon(e)))
def validate(obj):
    require(obj["scope"]=="TEST_ONLY" and obj["study"]==STUDY and obj["production_approved"] is False,"scope")
    rows=obj["rows"];require(len(rows)<=CAP,"200 STOP")
    prev=ZERO;seen=set()
    for r in rows:
        i=r["id"];require(type(i) is int and i>=MIN_ID and i not in seen and r["scope"]=="TEST_ONLY","ID/scope")
        require(r["previous"]==prev and r["hash"]==sha(canon({k:v for k,v in r.items() if k!="hash"})),"row chain")
        prev=r["hash"];seen.add(i)
    require(obj["head"]==prev,"chain head")
    return len(rows)
def seed():
    rows=[];prev=ZERO
    for i in range(199):
        row=make_row(MIN_ID+i,prev,"seed");rows.append(row);prev=row["hash"]
    obj={"scope":"TEST_ONLY","study":STUDY,"production_approved":False,"rows":rows,"head":prev}
    validate(obj);return obj
def append(obj,i,writer):
    validate(obj);require(len(obj["rows"])<CAP,"200 STOP")
    row=make_row(i,obj["head"],writer)
    result={**obj,"rows":obj["rows"]+[row],"head":row["hash"]}
    validate(result);return result
def require_append_only(old,new):
    require(validate(new)==validate(old)+1,"one append")
    require(new["rows"][:-1]==old["rows"],"prefix changed")

class Api:
    def __init__(self,token):
        require(bool(token),"GitHub token unavailable")
        self.token=token
    def request(self,method,endpoint,payload=None,expected=(200,)):
        require(endpoint.startswith("/repos/"+REPO+"/"),"repo escape")
        url="https://api.github.com"+endpoint
        request=urllib.request.Request(url,data=canon(payload) if payload is not None else None,method=method,
            headers={"Authorization":"Bearer "+self.token,"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28","Content-Type":"application/json","User-Agent":"FastFuture200-TEST-ONLY"})
        try:
            with urllib.request.urlopen(request,timeout=45) as r:
                body=r.read();status=r.status;headers=r.headers
        except urllib.error.HTTPError as ex:
            body=ex.read();status=ex.code;headers=ex.headers
        d=headers.get("Date");server=date_header(d)
        receipt={"method":method,"endpoint":endpoint,"status":status,"http_date":d,"server_utc":server.isoformat(),"request_id":headers.get("X-GitHub-Request-Id"),"response_sha256":sha(body)}
        require(status in expected,f"unexpected HTTP {status} {method} {endpoint}")
        return json.loads(body),receipt
    def api(self,method,suffix,payload=None,expected=(200,)):
        return self.request(method,"/repos/"+REPO+suffix,payload,expected)
    def ref(self):
        return self.api("GET","/git/ref/heads/"+BRANCH)
    def prepare(self,parent,content,tag):
        # The candidate is an unattached commit; no branch update here.
        c,cr=self.api("GET","/git/commits/"+parent)
        tree,tr=self.api("POST","/git/trees",{"base_tree":c["tree"]["sha"],"tree":[{"path":PATH,"mode":"100644","type":"blob","content":content.decode()}]},(201,))
        commit,rr=self.api("POST","/git/commits",{"message":"TEST_ONLY FastFuture200 CAS "+tag,"tree":tree["sha"],"parents":[parent]},(201,))
        require(commit["parents"][0]["sha"]==parent,"wrong parent")
        return {"sha":commit["sha"],"parent":parent,"receipts":[cr,tr,rr],"payload_sha256":sha(content)}
    def publish(self,prepared):
        # Non-fast-forward update is the server-enforced CAS: force is never allowed.
        return self.api("PATCH","/git/refs/heads/"+BRANCH,{"sha":prepared["sha"],"force":False},(200,409,422))
    def read_at(self,commit):
        d,r=self.api("GET","/contents/"+PATH+"?ref="+commit)
        raw=base64.b64decode(d["content"],validate=False)
        require(d["encoding"]=="base64" and d["path"]==PATH,"content mismatch")
        bsha=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()
        require(bsha==d["sha"],"blob identity mismatch")
        return raw,r,d["sha"]

def run():
    require(os.environ.get("GITHUB_REPOSITORY")==REPO and os.environ.get("GITHUB_REF")=="refs/heads/"+BRANCH,"branch guard")
    require(os.environ.get("GITHUB_EVENT_NAME")=="push","event guard")
    require(os.environ.get("TEST_ONLY")=="true","explicit scope")
    head=os.environ["GITHUB_SHA"];require(re.fullmatch(r"[a-f0-9]{40}",head),"bad head")
    a=Api(os.environ["GH_TEST_TOKEN"])
    out=pathlib.Path("cas-evidence");out.mkdir(exist_ok=True)
    ref,r0=a.ref();require(ref["object"]["sha"]==head,"branch moved before start")
    _,missing=a.api("GET","/contents/"+PATH+"?ref="+head,expected=(404,))
    report={"scope":"TEST_ONLY","study":STUDY,"real_locks":0,"production_approved":False,"run_id":os.environ["GITHUB_RUN_ID"],"run_attempt":os.environ["GITHUB_RUN_ATTEMPT"],"initial_commit":head,"initial_ref":r0,"initial_path_missing":missing}
    def save(): (out/"report.json").write_bytes(canon(report))
    save()
    # Seed is created from exactly the pinned workflow commit; never overwrite existing path.
    s=seed();raw=canon(s);(out/"seed199.json").write_bytes(raw)
    seed_commit=a.prepare(head,raw,"seed199");report["seed_candidate"]=seed_commit;save()
    ans,rs=a.publish(seed_commit);require(rs["status"]==200 and ans["object"]["sha"]==seed_commit["sha"],"seed CAS rejected")
    b,rb,blob=a.read_at(seed_commit["sha"]);require(b==raw,"seed byte readback")
    initial_ref,iref=a.ref();require(initial_ref["object"]["sha"]==seed_commit["sha"],"seed ref drift")
    report.update(seed_publish=rs,seed_readback=rb,seed_blob=blob,seed_ref=iref);save()
    # Both candidates share exactly the same parent and the same ledger path.
    choices=[append(s,MIN_ID+199,"A"),append(s,MIN_ID+200,"B")]
    for obj in choices:require_append_only(s,obj)
    raws=[canon(x) for x in choices]
    for k,b in zip(("A","B"),raws):(out/f"candidate{k}.json").write_bytes(b)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        prep=list(pool.map(lambda x:a.prepare(seed_commit["sha"],x[1],"writer"+x[0]),zip(("A","B"),raws)))
    report["writers_candidates"]=prep;save()
    # Synchronize the actual requests, not just preparation.
    import threading
    gate=threading.Barrier(2)
    def writer(p):
        gate.wait(timeout=20)
        return a.publish(p)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(writer,prep))
    statuses=[r["status"] for _,r in results]
    report["writers_publish"]=[r for _,r in results];save()
    require(sorted(statuses)[0]==200 and sorted(statuses)[1] in (409,422),"not one winner")
    winner=statuses.index(200);loser=1-winner
    valid=prep[winner]["sha"];require(results[winner][0]["object"]["sha"]==valid,"winner sha")
    f,rf=a.ref();require(f["object"]["sha"]==valid,"post-CAS ref mismatch")
    got,gr,gb=a.read_at(valid);require(got==raws[winner],"winner bytes mismatch")
    require(validate(json.loads(got))==200,"winner cap")
    # Stale request from losing candidate must still fail; no silent overwrite.
    _,stale=a.publish(prep[loser]);require(stale["status"] in (409,422),"stale writer accepted")
    f2,rf2=a.ref();require(f2["object"]["sha"]==valid,"stale request changed ref")
    got2,gr2,gb2=a.read_at(valid);require(got2==got and gb2==gb,"second readback mismatch")
    (out/"winner200.json").write_bytes(got2)
    rejected=False
    try:append(json.loads(got2),MIN_ID+201,"C")
    except ValueError as ex:rejected=str(ex)=="200 STOP"
    require(rejected,"201 did not stop")
    # Server-time evidence is observed over GitHub HTTPS, not a local clock or signed independent proof.
    publish_t=instant(results[winner][1]["server_utc"]);read_t=instant(gr2["server_utc"])
    require(publish_t<=read_t,"server time went backwards")
    require(read_t-publish_t<=dt.timedelta(minutes=5),"test readback too slow")
    early=(publish_t+dt.timedelta(hours=2)).isoformat()
    exact=(read_t+dt.timedelta(minutes=60)).isoformat()
    late=(read_t+dt.timedelta(minutes=60)-dt.timedelta(seconds=1)).isoformat()
    checks={"before_60min":deadline_ok(read_t.isoformat(),early),"exact_60min":deadline_ok(read_t.isoformat(),exact),"late_by_one_second_rejected":not deadline_ok(read_t.isoformat(),late)}
    require(all(checks.values()),"time boundary")
    report.update(winner="AB"[winner],winner_commit=valid,winner_blob=gb,winner_sha256=sha(got),winner_ref=rf,winner_readback=gr,stale_rejection=stale,final_ref=rf2,final_readback=gr2,counts={"seed":199,"final":200,"201_rejected_before_api":rejected},time_checks=checks,server_time_scope="GitHub HTTPS response Date; synthetic deadline, no real game",status="PASS")
    save()
    print(json.dumps({k:report[k] for k in ("status","winner","winner_commit","winner_blob","winner_sha256","counts","time_checks")},indent=2))
if __name__=="__main__":run()
