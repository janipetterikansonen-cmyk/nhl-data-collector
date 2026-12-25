"""Local TEST_ONLY persistent locking rehearsal. No network, no real NHL IDs,
no production credentials, no trustworthy external time attestation.
A real adapter and hosted CAS/readback are deliberately absent.
"""
import contextlib, copy, datetime as dt, json, pathlib, re, sqlite3
from engine import (STUDY, canonical, sha, when, require, index_games, rates, predict, score, MODELS)

ZERO="0"*64
CAP=200
MOCK_MIN_ID=9_900_000_000   # Deliberately outside real NHL game IDs.
CODE_SHA=sha(pathlib.Path(__file__).with_name("engine.py").read_bytes())
MAX_SCHEDULE_AGE=dt.timedelta(minutes=15) # draft proposed guard, not a live setting
MIN_LEAD=dt.timedelta(minutes=60)

def mock(obj):
    require(obj.get("scope")=="TEST_ONLY","TEST_ONLY only")

def digest(value):
    require(type(value) is str and re.fullmatch(r"[a-f0-9]{64}",value) is not None,"invalid hash")
    return value

def identity(f):
    require(type(f["id"]) is int and f["id"]>=MOCK_MIN_ID and f["home"]!=f["away"] and f["gameType"]==2,"synthetic regular-season fixture only")
    return (f["id"],f["home"],f["away"],f["gameType"])

def normalize_time(s):
    return when(s).isoformat()

def regulation_totals(result):
    periods=result["periods"]
    require([p["number"] for p in periods]==[1,2,3] and all(p["type"]=="REG" and type(p["hg"]) is int and type(p["ag"]) is int and min(p["hg"],p["ag"])>=0 for p in periods),"regulation only")
    return sum(p["hg"] for p in periods),sum(p["ag"] for p in periods)

def milestone_summary(s):
    require(0<=s["scored"]<=s["reserved_total"]<=CAP and s["hold"]+s["pending"]+s["scored"]<=s["reserved_total"],"inconsistent milestone counts")
    return {"reserved":s["reserved_total"],"scored":s["scored"],"hold":s["hold"],"pending":s["pending"],
            "stop_new":s["reserved_total"]==CAP,"interim_descriptive":s["scored"]>=100,
            "final_complete":s["scored"]==CAP,"final_if_deadline_now":"FINAL_200" if s["scored"]==CAP else "INCOMPLETE"}

def check_envelope(e, write_at):
    mock(e); f=e["fixture"];ident=identity(f)
    require(f["state"]=="FUT","fixture not FUT")
    wt=when(write_at); start=when(f["start"]); earliest=when(f["earliest_start"])
    require(earliest<=start and wt<=earliest-MIN_LEAD,"reservation after deadline")
    sch=e["schedule"];mock(sch)
    require(sch["complete"] is True and sch["sha256"]==sha(canonical(sch["games"])),"schedule completeness/hash")
    st=when(sch["seen_at"]);require(dt.timedelta(0)<=wt-st<=MAX_SCHEDULE_AGE,"schedule stale/future")
    si={}
    for g in sch["games"]:
        require(type(g["id"]) is int and g["id"] not in si and g["home"]!=g["away"],"schedule duplicate/malformed")
        when(g["start"])
        si[g["id"]]=g
    require(si.get(f["id"])==f,"fixture differs from schedule")
    source=e["source"];mock(source)
    published=when(source["published_at"])
    require(bool(source["run_id"]) and source["code_sha256"]==CODE_SHA,"source run/code mismatch")
    require(dt.timedelta(0)<=wt-published<=dt.timedelta(hours=72),"source stale/future")
    history=source["games"]
    require(source["sha256"]==sha(canonical(history)),"history hash")
    ix=index_games(history)
    require(f["id"] not in ix,"target leaked")
    chosen=set()
    for team in (f["home"],f["away"]):
        own=[g for g in si.values() if team in (g["home"],g["away"]) and g["gameType"]==2 and g["id"]!=f["id"] and when(g["start"])<wt]
        require(not any(g["state"] not in ("OFF","PPD","CANCELLED") for g in own),"unresolved prior fixture")
        off=[g for g in own if g["state"]=="OFF"]
        latest=sorted(off,key=lambda g:(when(g["start"]),g["id"]))[-30:]
        ids=[g["id"] for g in latest]
        require(len(ids)==30 and e["windows"][team]==ids,"not latest 30")
        for sg in latest:
            i=sg["id"];require(i in ix,"latest OFF missing")
            h=ix[i]; require(h["state"]=="OFF" and h["gameType"]==2 and when(h["start"])==when(sg["start"]),"history/schedule identity")
            require({t["team"] for t in h["teams"]}=={sg["home"],sg["away"]},"history teams")
            observed=when(sg["off_observed_at"])
            require(when(sg["start"])<observed<=min(st,published) and when(h["off_observed_at"])==observed,"OFF observed too late")
            require(when(h["event_observed_at"])<=published and when(h["event_observed_at"])>=observed,"event publication timing")
            require(h["event_verified"] is True and h["goals_verified"] is True,"event not verified")
            digest(h["official_pbp_sha256"]);digest(h["fast_event_sha256"])
        chosen.update(ids)
    require(set(ix)==chosen,"source must contain exact union of two windows")
    prediction=predict(*(rates(t,e["windows"][t],ix) for t in (f["home"],f["away"])))
    require(e["prediction_sha256"]==sha(canonical(prediction)),"prediction mismatch")
    return {"fixture":f,"windows":e["windows"],"source_sha256":source["sha256"],"source_run":source["run_id"],"schedule_sha256":sch["sha256"],"code_sha256":CODE_SHA,"prediction":prediction,"prediction_sha256":e["prediction_sha256"],"envelope_sha256":sha(canonical(e)),"envelope":e}

class Ledger:
    def __init__(self,path):
        self.path=pathlib.Path(path)
        # File name itself is scoped; a production path cannot be opened.
        require(self.path.name.startswith("test_only_") and self.path.suffix==".sqlite","TEST_ONLY filename required")
        self.connect().close()
    def connect(self):
        c=sqlite3.connect(self.path,timeout=20,isolation_level=None)
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA synchronous=FULL")
        c.execute("PRAGMA busy_timeout=20000")
        c.execute("""CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, game_id INTEGER NOT NULL,
                   kind TEXT NOT NULL, payload BLOB NOT NULL, prev TEXT NOT NULL, hash TEXT NOT NULL UNIQUE)""")
        c.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_reserve ON events(game_id) WHERE kind='RESERVE'")
        c.execute("CREATE TRIGGER IF NOT EXISTS no_update BEFORE UPDATE ON events BEGIN SELECT RAISE(ABORT,'append only'); END")
        c.execute("CREATE TRIGGER IF NOT EXISTS no_delete BEFORE DELETE ON events BEGIN SELECT RAISE(ABORT,'append only'); END")
        return c

    @staticmethod
    def _read(c):
        prev=ZERO;seq=0;state={}; last_key=None
        for n,i,k,b,p,h in c.execute("SELECT seq,game_id,kind,payload,prev,hash FROM events ORDER BY seq"):
            raw=bytes(b);e=json.loads(raw)
            require(n==seq+1 and p==prev and raw==canonical(e),"ledger ordering/canonical")
            require(h==sha(canonical({"seq":n,"id":i,"kind":k,"prev":p,"payload":e})),"ledger hash")
            require(e.get("scope")=="TEST_ONLY" and e.get("study")==STUDY,"scope")
            t=when(e["at"])
            if k=="RESERVE":
                f=e["fixture"]; require(i not in state and i==identity(f)[0] and len(state)<CAP,"ledger reservation")
                key=(when(f["start"]),i)
                require(last_key is None or key>last_key,"reservation order");last_key=key
                state[i]={"state":"RESERVED","fixture":f,"earliest":when(f["earliest_start"]),"start":when(f["start"]),"last":t,"reserve_at":t,"confirm_at":None,"reserve_hash":h,"reserve_payload_sha":sha(raw),"payload":e,"schedule_state":"FUT","result":None}
            else:
                require(i in state and t>=state[i]["last"],"missing reservation or time reversal")
                s=state[i];s["last"]=t
                if k=="CONFIRM":
                    require(s["state"]=="RESERVED" and t<=s["earliest"]-MIN_LEAD and e["reserve_hash"]==s["reserve_hash"] and e["readback_sha256"]==s["reserve_payload_sha"],"invalid confirm")
                    s["confirm_at"]=t;s["state"]="CONFIRMED"
                elif k=="SCHEDULE":
                    f=e["fixture"];require(identity(f)==identity(s["fixture"]),"revised fixture identity")
                    s["start"]=when(f["start"]);s["earliest"]=min(s["earliest"],s["start"],when(f["earliest_start"]))
                    s["schedule_state"]=f["state"]
                    if f["state"]=="CANCELLED" or (s["confirm_at"] or s["reserve_at"])>s["earliest"]-MIN_LEAD:
                        s["state"]="HOLD"
                elif k=="RESULT":
                    require(s["state"]=="CONFIRMED" and s["schedule_state"]=="OFF","result without eligible confirmation/OFF")
                    s["result"]=e;s["state"]="SCORED"
                elif k=="CORRECTION":
                    require(s["state"]=="SCORED","correction no prior result")
                    s["state"]="HOLD"
                else:raise ValueError("unrecognized event")
            prev=h;seq=n
        return prev,seq,state,last_key

    def snapshot(self):
        with contextlib.closing(self.connect()) as c:
            c.execute("BEGIN")
            try:
                head,seq,state,_=self._read(c)
                return {"head":head,"events":seq,"reserved_total":len(state),"confirmed":sum(s["state"] in ("CONFIRMED","SCORED") for s in state.values()),
                        "scored":sum(s["state"]=="SCORED" for s in state.values()),"hold":sum(s["state"]=="HOLD" for s in state.values()),"pending":sum(s["state"]=="RESERVED" for s in state.values()),"states":{i:s["state"] for i,s in state.items()}}
            finally:c.rollback()

    def _append(self,expected,kind,i,at,make):
        digest(expected);now=when(at)
        with contextlib.closing(self.connect()) as c:
            c.execute("BEGIN IMMEDIATE")
            try:
                head,seq,state,last_key=self._read(c)
                require(head==expected,"CAS conflict")
                if i in state:require(now>=state[i]["last"],"time reversal")
                payload={"scope":"TEST_ONLY","study":STUDY,"at":normalize_time(at),**make(state,last_key)}
                n=seq+1;raw=canonical(payload);h=sha(canonical({"seq":n,"id":i,"kind":kind,"prev":head,"payload":payload}))
                c.execute("INSERT INTO events VALUES(?,?,?,?,?,?)",(n,i,kind,raw,head,h))
                # Prove full projection is valid before committing, not only new row.
                require(self._read(c)[0]==h,"precommit verification")
                c.commit()
            except BaseException:
                c.rollback();raise
        # Independent connection for post-commit readback. A failure is an uncertain
        # reservation; caller must inspect current state and never blindly retry.
        with contextlib.closing(self.connect()) as c:
            row=c.execute("SELECT payload,hash FROM events WHERE seq=?",(n,)).fetchone()
            require(row==(raw,h),"postcommit readback mismatch")
        return {"head":h,"seq":n,"payload_sha256":sha(raw),"kind":kind,"id":i}

    def reserve(self,e,at,expected):
        f=e["fixture"];i=identity(f)[0]
        def make(state,last_key):
            require(len(state)<CAP,"200 STOP")
            require(i not in state,"duplicate reservation")
            require(last_key is None or (when(f["start"]),i)>last_key,"out of order")
            return check_envelope(e,at)
        return self._append(expected,"RESERVE",i,at,make)

    def confirm(self,i,receipt,expected):
        mock(receipt);at=receipt["readback_at"]
        def make(state,_):
            require(i in state,"unknown reservation");s=state[i]
            require(s["state"]=="RESERVED" and s["schedule_state"]=="FUT","not confirmable")
            require(receipt["reserve_hash"]==s["reserve_hash"] and receipt["readback_sha256"]==s["reserve_payload_sha"],"readback mismatch")
            require(when(at)<=s["earliest"]-MIN_LEAD,"late confirmation")
            return {"reserve_hash":receipt["reserve_hash"],"readback_sha256":receipt["readback_sha256"]}
        return self._append(expected,"CONFIRM",i,at,make)

    def observe_schedule(self,f,receipt,expected):
        mock(receipt);i=identity(f)[0];at=receipt["seen_at"]
        def make(state,_):
            require(i in state,"unknown reservation");s=state[i]
            require(identity(f)==identity(s["fixture"]),"fixture identity changed")
            require(f["state"] in ("FUT","PPD","CANCELLED","OFF"),"unknown state")
            require(s["state"]!="HOLD","terminal HOLD")
            require(s["state"]!="SCORED","use explicit correction for scored fixture")
            require(when(f["earliest_start"])<=when(f["start"]),"invalid earliest start")
            require(receipt["sha256"]==sha(canonical(f)),"schedule revision digest")
            require(f["state"]!="OFF" or when(at)>when(f["start"]),"OFF before start")
            require(s["schedule_state"]!="OFF" or f["state"] in ("OFF","CANCELLED"),"OFF cannot revert")
            return {"fixture":f,"schedule_sha256":receipt["sha256"]}
        return self._append(expected,"SCHEDULE",i,at,make)

    def settle(self,result,receipt,expected):
        mock(receipt);i=identity(result)[0];at=receipt["seen_at"]
        def make(state,_):
            require(i in state,"unknown reservation");s=state[i]
            require(identity(result)==identity(s["fixture"]) and result["state"]=="OFF" and when(result["start"])==s["start"],"result identity/start")
            require(when(at)>s["start"] and s["schedule_state"]=="OFF" and s["state"]=="CONFIRMED","not eligible to score")
            require(receipt["sha256"]==sha(canonical(result)),"result digest")
            hg,ag=regulation_totals(result)
            predictions=s["payload"]["prediction"]
            return {"result":result,"result_sha256":receipt["sha256"],"hg":hg,"ag":ag,"scores":{m:score(predictions[m],hg,ag) for m in MODELS}}
        return self._append(expected,"RESULT",i,at,make)

    def correction(self,result,receipt,expected):
        # Credible corrected official result after scoring invalidates, never overwrites.
        mock(receipt);i=identity(result)[0];at=receipt["seen_at"]
        def make(state,_):
            require(i in state and state[i]["state"]=="SCORED","no scored result")
            s=state[i]
            require(identity(result)==identity(s["fixture"]) and result["state"]=="OFF" and when(result["start"])==s["start"],"corrected identity")
            require(receipt["sha256"]==sha(canonical(result)),"correction digest")
            require(receipt["sha256"]!=s["result"]["result_sha256"],"identical result")
            regulation_totals(result)
            require(result.get("periods")!=s["result"]["result"]["periods"],"no changed regulation periods")
            return {"result":result,"corrected_result_sha256":receipt["sha256"],"previous_result_sha256":s["result"]["result_sha256"]}
        return self._append(expected,"CORRECTION",i,at,make)

    def milestones(self):
        return milestone_summary(self.snapshot())
