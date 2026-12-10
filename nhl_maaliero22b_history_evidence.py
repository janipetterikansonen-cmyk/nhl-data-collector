import gzip,hashlib,sys
from pathlib import Path
def preserve(source,root):
    raw=Path(source).read_bytes()
    sha=hashlib.sha256(raw).hexdigest()
    root=Path(root); root.mkdir(parents=True,exist_ok=True)
    p=root/(sha+".csv.gz")
    if p.exists():
        if gzip.decompress(p.read_bytes())!=raw: raise ValueError("Existing history differs")
    else:
        with p.open("xb") as f: f.write(gzip.compress(raw,mtime=0))
    if hashlib.sha256(gzip.decompress(p.read_bytes())).hexdigest()!=sha: raise ValueError("History hash")
    print(sha,p.stat().st_size)
    return p
def check_budget(root, file_limit=95*1024**2, total_limit=1024**3):
    files=list(Path(root).glob("*.csv.gz"))
    sizes=[p.stat().st_size for p in files]
    if any(n>file_limit for n in sizes): raise ValueError("Evidence file limit exceeded")
    if sum(sizes)>total_limit: raise ValueError("Evidence storage budget exceeded")
    return sum(sizes)
if __name__=="__main__":
    if sys.argv[1]=="--check-budget": print(check_budget(sys.argv[2]))
    else: preserve(sys.argv[1],sys.argv[2])
