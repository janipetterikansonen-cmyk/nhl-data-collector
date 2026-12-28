"""A read-back comparison includes every artifact member, not only manifest presence."""
import pathlib,sys,zipfile,json
from campaign import sha,req,canon
P=pathlib.Path
def seal(p):
    p.mkdir(parents=True,exist_ok=True)
    req(not (p/"SHA256SUMS").exists(),"artifact already sealed")
    names=sorted(x for x in p.rglob("*") if x.is_file())
    req(bool(names),"no evidence files")
    (p/"SHA256SUMS").write_text("".join(sha(x.read_bytes())+"  "+x.relative_to(p).as_posix()+"\n" for x in names))
def readback(p,zfile,digest,out):
    req(sha(zfile.read_bytes())==digest.removeprefix("sha256:"),"uploaded ZIP digest")
    with zipfile.ZipFile(zfile) as z:
        names=z.namelist();req(z.testzip() is None and len(names)==len(set(names)),"ZIP CRC/duplicate names")
        files={x.relative_to(p).as_posix():x for x in p.rglob("*") if x.is_file()}
        # GitHub upload-artifact may include directory entries; no undeclared file entries.
        req(set(n for n in names if not n.endswith("/"))==set(files),"ZIP members")
        for n,x in files.items():req(z.read(n)==x.read_bytes(),"artifact byte mismatch "+n)
        h=z.read("SHA256SUMS");req(h==(p/"SHA256SUMS").read_bytes(),"manifest")
    req(not out.exists(),"readback receipt exists")
    out.write_bytes(canon({"scope":"TEST_ONLY","production_approved":False,"zip_sha256":sha(zfile.read_bytes()),"bytes":zfile.stat().st_size,"files":len(files),"byte_exact":True}))
    print("BYTE_EXACT_ARCHIVED",len(files),sha(zfile.read_bytes()))
if __name__=="__main__":
    if sys.argv[1]=="seal":seal(P(sys.argv[2]))
    else:readback(P(sys.argv[2]),P(sys.argv[3]),sys.argv[4],P(sys.argv[5]))
