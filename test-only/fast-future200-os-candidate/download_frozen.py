"""Download exact earlier authorized GitHub run artifact; no NHL/source calls."""
import os,urllib.request,hashlib,pathlib,zipfile,io
repo="janipetterikansonen-cmyk/nhl-data-collector"
assert os.environ["GITHUB_REPOSITORY"]==repo and os.environ["GITHUB_REF"]=="refs/heads/test-only/xg-replay59-20261225"
url=f"https://api.github.com/repos/{repo}/actions/artifacts/17842101255/zip"
# urllib strips auth on cross-host redirect unless explicitly retained by handler; enforce stripping.
class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        new=super().redirect_request(req,fp,code,msg,headers,newurl)
        if new and urllib.parse.urlparse(newurl).netloc!=urllib.parse.urlparse(req.full_url).netloc:
            new.remove_header("Authorization")
        return new
opener=urllib.request.build_opener(SafeRedirect())
r=urllib.request.Request(url)
r.add_unredirected_header("Authorization","Bearer "+os.environ["GH_TEST_TOKEN"])
r.add_header("Accept","application/vnd.github+json")
with opener.open(r,timeout=60) as f:b=f.read()
assert len(b)==119807 and hashlib.sha256(b).hexdigest()=="c15d5177cbfa63f7b35839f288cad86743ca007f2c156481d3e7f83560dc30a9"
with zipfile.ZipFile(io.BytesIO(b)) as z:
    assert z.testzip() is None
    entries=dict((n,z.read(n)) for n in z.namelist())
    for line in entries["SHA256SUMS"].decode().splitlines():
        h,n=line.split(maxsplit=1);assert hashlib.sha256(entries[n.removeprefix("./")]).hexdigest()==h
    p=pathlib.Path("frozen-input");p.mkdir()
    for n in ("fast-raw.json","fast-events.json","receipt.json","report.json"):
        (p/n).write_bytes(entries[n])
print("Pinned prior artifact exact, 10/10 manifest; frozen input only.")
