import os,unittest,zipfile,json,copy,pathlib,tempfile
from campaign import manifest,sha,canon
from sidecar import build,write_exclusive
from verify_game import common
from seal import seal,readback
P=pathlib.Path
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source=zipfile.ZipFile(os.environ["PILOT_SOURCE"]);full=zipfile.ZipFile(os.environ["PILOT_FULL"])
        g=2026020319
        cls.off=json.loads(source.read(f"source-snapshot-evidence/{g}/official-before.json"))
        cls.raw=json.loads(source.read(f"source-snapshot-evidence/{g}/fast-raw.json"))
        cls.trace=json.loads(full.read(f"{g}-direct-lineage.json"))
    def test_partition(self):
        m=manifest();self.assertEqual(sum(map(len,m["batches"])),474)
    def test_direct(self):
        s=build(self.off,self.raw,self.trace,{})
        self.assertEqual(s["official_events"],306)
        self.assertEqual(s["attempt_ids"],83)
    def test_swapped_ids(self):
        t=copy.deepcopy(self.trace);p=[i for i,x in enumerate(t) if x["eventId"] is not None][:2]
        a,b=p
        for k in ("eventId","sortOrder"):t[a][k],t[b][k]=t[b][k],t[a][k]
        with self.assertRaises(ValueError):build(self.off,self.raw,t,{})
    def test_shift_id(self):
        t=copy.deepcopy(self.trace);i=next(i for i,x in enumerate(t) if x["event_type"]=="CHANGE");t[i]["eventId"]=42
        with self.assertRaises(ValueError):build(self.off,self.raw,t,{})
    def test_raw_tamper(self):
        t=copy.deepcopy(self.raw);i=next(i for i,x in enumerate(t) if x["event_type"]=="SHOT");t[i]["x"]+=1
        with self.assertRaises(ValueError):build(self.off,t,self.trace,{})
    def test_missing_trace(self):
        with self.assertRaises(ValueError):build(self.off,self.raw,self.trace[:-1],{})
    def test_exclusive(self):
        with tempfile.TemporaryDirectory() as d:
            p=P(d)/"a";write_exclusive(p,{"a":1})
            with self.assertRaises(FileExistsError):write_exclusive(p,{"a":2})
            self.assertEqual(p.read_bytes(),b'{"a":1}')
    def test_receipt(self):
        u="https://api.nhle.com/stats/rest/en/shiftcharts?cayenneExp=gameId=123"
        raw=b"{}"
        r={"url":u,"response_url":u,"status":200,"started_at":"2026-12-28T00:00:00Z","fetched_at":"2026-12-28T00:00:01Z","http_date":"Mon, 28 Dec 2026 00:00:00 GMT","http_age":None,"bytes":2,"sha256":sha(raw)}
        common(r,raw,u)
        for k,v in [("http_age","901"),("http_date",None),("response_url","https://example.com/"),("sha256","bad"),("status",403)]:
            with self.subTest(k=k):
                with self.assertRaises(ValueError):common(dict(r,**{k:v}),raw,u)
    def test_archive(self):
        with tempfile.TemporaryDirectory() as p:
            b=P(p);d=b/"root";d.mkdir();(d/"a").write_bytes(b"abc");seal(d)
            zip=b/"test.zip"
            with zipfile.ZipFile(zip,"w") as z:
                for f in d.iterdir():z.write(f,f.name)
            readback(d,zip,sha(zip.read_bytes()),b/"receipt.json")
            (d/"a").write_text("wrong")
            with self.assertRaises(ValueError):readback(d,zip,sha(zip.read_bytes()),b/"other.json")
if __name__=="__main__":unittest.main()
