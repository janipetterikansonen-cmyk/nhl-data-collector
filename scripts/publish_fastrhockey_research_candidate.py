"""Publish a verified candidate to an isolated local research cache, never main."""
import hashlib,json,os,tempfile
from pathlib import Path
def publish(candidate,receipt,dest):
    raw=Path(candidate).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==receipt["sha256"]
    p=json.loads(raw)
    assert p["production_approved"] is False and len(p["teams"])==32
    assert len(p["games"])==receipt["games"]
    dest=Path(dest)
    if dest.exists():
        old=json.loads(dest.read_bytes())
        assert old["as_of"]<=p["as_of"]
        previous={g["id"]:g for g in old["games"]}
        current={g["id"]:g for g in p["games"]}
        assert all(current.get(k)==v for k,v in previous.items())
    fd,tmp=tempfile.mkstemp(dir=dest.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(raw);f.flush();os.fsync(f.fileno())
        os.replace(tmp,dest)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
    assert dest.read_bytes()==raw
if __name__=="__main__":
    publish("fastrhockey-candidate.json",json.loads(Path("fastrhockey-candidate-receipt.json").read_text()),"fastrhockey-accepted-research.json")
