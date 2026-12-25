"""Envelope built from synthetic raw receipts; real isolated GitHub transport only.
Source event times and eventual result are simulation, never live proof."""
import copy, datetime as dt, json, pathlib, os, re, hashlib, base64, tempfile
from engine import canonical, sha, when, require, index_games, rates, predict, STUDY
from ledger import check_envelope, CODE_SHA, MOCK_MIN_ID, Ledger, ZERO
from remote_cas import Api, REPO, BRANCH, instant

PATH="test-only/fast-future200-integrated/ledger-stage4-20261225.json"
MIN_LEAD=dt.timedelta(minutes=61) # extra proposed margin, TEST_ONLY only

def build(at):
    t=when(at); start=t+dt.timedelta(hours=2)
    f={"id":MOCK_MIN_ID+800,"home":"TEST_A","away":"TEST_B","gameType":2,"state":"FUT","start":start.isoformat(),"earliest_start":start.isoformat(),"date":start.date().isoformat()}
    schedule=[];hist=[];raw={}
    for i in range(31):
        g=MOCK_MIN_ID+1000+i; s=t-dt.timedelta(days=32-i)
        sg={"id":g,"home":f["home"],"away":f["away"],"start":s.isoformat(),"off_observed_at":(s+dt.timedelta(hours=3)).isoformat(),"state":"OFF","gameType":2}
        schedule.append(sg)
        if i:
            teams=[{"team":f["home"],"goals":2+i%4,"xg":2.5+i%4*.3},{"team":f["away"],"goals":1+i%3,"xg":2.1+i%3*.25}]
            pbp={"scope":"TEST_ONLY","id":g,"teams":[{"team":x["team"],"goals":x["goals"]} for x in teams],"observed_at":sg["off_observed_at"]}
            fast={"scope":"TEST_ONLY","id":g,"teams":[{"team":x["team"],"xg":x["xg"]} for x in teams],"observed_at":(s+dt.timedelta(hours=4)).isoformat()}
            raw[str(g)]={"official":pbp,"fast":fast}
            hist.append({"id":g,"state":"OFF","gameType":2,"start":sg["start"],"off_observed_at":sg["off_observed_at"],"event_observed_at":fast["observed_at"],"event_verified":True,"goals_verified":True,"official_pbp_sha256":sha(canonical(pbp)),"fast_event_sha256":sha(canonical(fast)),"teams":teams})
    schedule.append(f); ids=[x["id"] for x in hist]; windows={f["home"]:ids,f["away"]:ids}
    p=predict(*(rates(x,ids,index_games(hist)) for x in (f["home"],f["away"])))
    e={"scope":"TEST_ONLY","fixture":f,"windows":windows,"schedule":{"scope":"TEST_ONLY","complete":True,"seen_at":(t-dt.timedelta(minutes=2)).isoformat(),"games":schedule,"sha256":sha(canonical(schedule))},"source":{"scope":"TEST_ONLY","published_at":(t-dt.timedelta(minutes=5)).isoformat(),"run_id":"synthetic-source","code_sha256":CODE_SHA,"games":hist,"sha256":sha(canonical(hist))},"prediction_sha256":sha(canonical(p))}
    return {"scope":"TEST_ONLY","envelope":e,"raw_receipts":raw}

def validate(bundle, at):
    require(bundle["scope"]=="TEST_ONLY","scope")
    e=bundle["envelope"];raw=bundle["raw_receipts"]
    require(set(raw)=={str(g["id"]) for g in e["source"]["games"]},"raw coverage")
    for g in e["source"]["games"]:
        rr=raw[str(g["id"])];o,x=rr["official"],rr["fast"]
        require(g["id"]>=MOCK_MIN_ID and o["id"]==x["id"]==g["id"] and o["scope"]==x["scope"]=="TEST_ONLY","synthetic receipt identity")
        require(sha(canonical(o))==g["official_pbp_sha256"] and sha(canonical(x))==g["fast_event_sha256"],"raw digest")
        require(o["observed_at"]==g["off_observed_at"] and x["observed_at"]==g["event_observed_at"],"raw time")
        require(o["teams"]==[{"team":v["team"],"goals":v["goals"]} for v in g["teams"]] and x["teams"]==[{"team":v["team"],"xg":v["xg"]} for v in g["teams"]],"raw numerical mismatch")
    require(all(g["id"]>=MOCK_MIN_ID for g in e["schedule"]["games"]),"synthetic schedule only")
    return check_envelope(e,at)

def reserve_doc(bundle, at):
    p=validate(bundle,at)
    body={"scope":"TEST_ONLY","study":STUDY,"production_approved":False,"kind":"RESERVE","at":at,"bundle":bundle,"validated":{k:v for k,v in p.items() if k!="envelope"}}
    return dict(body,hash=sha(canonical(body)))

def assert_deadline(at, reserve):
    require(when(at)<=when(reserve["bundle"]["envelope"]["fixture"]["earliest_start"])-MIN_LEAD,"61-minute test margin missed")
    validate(reserve["bundle"],at)

def confirm_doc(reserve, evidence):
    require(reserve==reserve_doc(reserve["bundle"],reserve["at"]),"reserve changed")
    for key in ("publish","readback","ref"):
        r=evidence[key];require(r["status"]==200,"server failure");assert_deadline(r["server_utc"],reserve)
    require(when(reserve["at"])<=when(evidence["publish"]["server_utc"])<=when(evidence["readback"]["server_utc"])<=when(evidence["ref"]["server_utc"]),"server chronology")
    require(evidence["sha256"]==sha(canonical(reserve)),"readback hash")
    body={"scope":"TEST_ONLY","study":STUDY,"production_approved":False,"kind":"CONFIRM","reserve":reserve,"evidence":evidence}
    return dict(body,hash=sha(canonical(body)))

class IntegratedApi(Api):
    def prepare(self,parent,content,tag):
        c,cr=self.api("GET","/git/commits/"+parent)
        tree,tr=self.api("POST","/git/trees",{"base_tree":c["tree"]["sha"],"tree":[{"path":PATH,"mode":"100644","type":"blob","content":content.decode()}]},(201,))
        commit,rr=self.api("POST","/git/commits",{"message":"TEST_ONLY FastFuture200 envelope "+tag,"tree":tree["sha"],"parents":[parent]},(201,))
        require(commit["parents"][0]["sha"]==parent,"wrong parent")
        return {"sha":commit["sha"],"parent":parent,"receipts":[cr,tr,rr],"payload_sha256":sha(content)}
    def read_at(self,commit):
        d,r=self.api("GET","/contents/"+PATH+"?ref="+commit)
        raw=base64.b64decode(d["content"])
        require(d["path"]==PATH and d["encoding"]=="base64" and d["sha"]==hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest(),"blob mismatch")
        return raw,r,d["sha"]

def publish_checked(a,parent,doc):
    raw=canonical(doc);p=a.prepare(parent,raw,doc["kind"])
    before,br=a.ref();require(before["object"]["sha"]==parent,"branch moved")
    ans,pub=a.publish(p);require(pub["status"]==200 and ans["object"]["sha"]==p["sha"],"CAS rejected")
    b,rb,blob=a.read_at(p["sha"]);require(b==raw,"byte readback")
    f,fr=a.ref();require(f["object"]["sha"]==p["sha"],"ref drift")
    return {"candidate":p,"commit":p["sha"],"blob":blob,"sha256":sha(b),"pre_ref":br,"publish":pub,"readback":rb,"ref":fr}

def run():
    require(os.environ.get("TEST_ONLY")=="true" and os.environ.get("GITHUB_REPOSITORY")==REPO and os.environ.get("GITHUB_REF")=="refs/heads/"+BRANCH and os.environ.get("GITHUB_EVENT_NAME")=="push","guard")
    a=IntegratedApi(os.environ["GH_TEST_TOKEN"]); head=os.environ["GITHUB_SHA"]
    require(re.fullmatch(r"[a-f0-9]{40}",head),"head")
    f,r=a.ref();require(f["object"]["sha"]==head,"head mismatch")
    _,missing=a.api("GET","/contents/"+PATH+"?ref="+head,expected=(404,))
    out=pathlib.Path("integrated-evidence");out.mkdir(exist_ok=True)
    rep={"scope":"TEST_ONLY","real_locks":0,"initial_commit":head,"initial_ref":r,"path_missing":missing,"run_id":os.environ["GITHUB_RUN_ID"],"run_attempt":os.environ["GITHUB_RUN_ATTEMPT"]}
    def save(): (out/"report.json").write_bytes(canonical(rep))
    save()
    # Actual GitHub Date anchors a wholly fictional fixture and source receipts.
    _,clock=a.ref();at=clock["server_utc"]
    reserve=reserve_doc(build(at),at);assert_deadline(at,reserve)
    (out/"reserve.json").write_bytes(canonical(reserve))
    e=publish_checked(a,head,reserve);rep["reserve"]=e;save()
    confirm=confirm_doc(reserve,e)
    (out/"confirm.json").write_bytes(canonical(confirm))
    c=publish_checked(a,e["commit"],confirm);rep["confirm"]=c;save()
    for key in ("publish","readback","ref"):assert_deadline(c[key]["server_utc"],reserve)
    require(when(c["publish"]["server_utc"])>=when(e["ref"]["server_utc"]),"confirm before reserve")
    old,oldr,oldblob=a.read_at(e["commit"]);require(old==canonical(reserve) and oldblob==e["blob"],"historical reserve changed")
    rep.update(status="PASS_TEST_ONLY",old_reserve_readback=oldr,real_source=False,real_fixture=False,clock=clock,confirmed_at=c["ref"]["server_utc"]);save()
    print(json.dumps({"status":rep["status"],"reserve":e["commit"],"confirm":c["commit"],"sha256":c["sha256"],"confirmed_at":rep["confirmed_at"]}))
if __name__=="__main__":run()
