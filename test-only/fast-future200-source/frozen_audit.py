"""Re-read one immutable prior artifact without fetching new hockey data."""
import pathlib,zipfile,sys,json,shutil,tempfile
from inventory import sha,req,canon
from verify_snapshot import audit,LEGACY_RUN,LEGACY_HEAD
from collision_audit import audit as collision_audit
P=pathlib.Path
PIN="8923487c18cc850a0c3560726230fe0d79da1af7020572d477d6a187de9515e3"
def run(archive,out):
    req(archive.stat().st_size==2184638 and sha(archive.read_bytes())==PIN,"archive pin")
    with tempfile.TemporaryDirectory() as tmp:
        base=P(tmp)
        with zipfile.ZipFile(archive) as z:
            req(len(z.namelist())==149 and len(set(z.namelist()))==149,"archive count")
            req(all(not P(n).is_absolute() and ".." not in P(n).parts for n in z.namelist()),"zip path")
            z.extractall(base)
        manifest=base/"SHA256SUMS"
        files={}
        for line in manifest.read_text().splitlines():
            h,n=line.split("  ",1);p=base/n
            req(p.is_file() and sha(p.read_bytes())==h,"manifest member")
            files[p.resolve()]=h
        req(set(files)=={p.resolve() for p in base.rglob("*") if p.is_file() and p.name!="SHA256SUMS"},"manifest coverage")
        req({p.relative_to(base).as_posix() for p in base.rglob("SHA256SUMS")}=={"SHA256SUMS","os-audit/SHA256SUMS"},"unexpected nested manifest")
        for line in (base/"os-audit/SHA256SUMS").read_text().splitlines():
            h,n=line.split("  ",1);req(sha((base/"os-audit"/n).read_bytes())==h,"OS manifest member")
        root=base/"source-snapshot-evidence"
        for name in ("environment-audit.json","os-verification.json"):shutil.copyfile(base/name,root/name)
        req(sha(P("inventory-index.json").read_bytes())=="37f804a73b08f67d3f192fe0203b0a758558bb1d9f447b388247b955cd7f972f","inventory index pin")
        req(sha(P("targets.json").read_bytes())=="e3c19db6e93f0f40cf799fdbc1d1d85c6fb69da4303513dcfd84dd268444b96b","targets pin")
        result=audit(root,P("targets.json"),P("inventory-index.json"),LEGACY_RUN,LEGACY_HEAD)
        diag=collision_audit(root,P("targets.json"))
        req(result["verified"]==17 and result["held"]==2,"strict count")
        req({x["id"] for x in result["records"] if x["status"]=="HOLD"}==set(diag["collision_ids"])=={2026020319,2026020487},"hold IDs")
        req(diag["ordered_match_games"]==19,"ordered count")
        out.mkdir(exist_ok=True,parents=True)
        for name,doc in (("pilot-verification.json",result),("collision-audit.json",diag),("archive-verification.json",{"artifact_id":17871732341,"sha256":PIN,"bytes":archive.stat().st_size,"manifest_entries":len(files),"scope":"TEST_ONLY","production_approved":False})):
            (out/name).write_bytes(canon(doc))
        print("PASS archived 19; strict 17 verified / 2 HOLD; diagnostic 19 ordered; no production locks")
if __name__=="__main__":run(P(sys.argv[1]),P(sys.argv[2]))
