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
if __name__=="__main__": preserve(sys.argv[1],sys.argv[2])
