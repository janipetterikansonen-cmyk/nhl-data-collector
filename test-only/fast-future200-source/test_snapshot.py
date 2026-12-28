import unittest,copy,datetime as dt
from verify_snapshot import compare_events,verify_receipt,identity_rows,validate_fast_identity,age_value,receipt_mode,LEGACY_RUN,LEGACY_HEAD,SCHEMA
from inventory import canon,sha
def sample():
    return [{"event_id":i,"period":i,"event_type":"SHOT","team":"A","time":"01:00","player":1,"x":1,"y":1} for i in (1,2,3)]
def fixture():
    x={"id":2026020001,"home":"A","away":"B","start":"2026-12-24T00:00:00Z"}
    j={"id":x["id"],"gameType":2,"gameState":"OFF","startTimeUTC":x["start"],"homeTeam":{"abbrev":"A","id":1},"awayTeam":{"abbrev":"B","id":2},"plays":[{"eventId":i,"periodDescriptor":{"number":i,"periodType":"REG"},"typeDescKey":"shot-on-goal","timeInPeriod":"01:00","details":{"eventOwnerTeamId":1,"shootingPlayerId":1,"xCoord":1,"yCoord":1}} for i in (1,2,3)]}
    b=canon(j);r={"url":f"https://api-web.nhle.com/v1/gamecenter/{x['id']}/play-by-play","status":200,"started_at":"2026-12-25T10:00:00Z","fetched_at":"2026-12-25T10:00:01Z","http_date":"Fri, 25 Dec 2026 10:00:00 GMT","http_age":"0","bytes":len(b),"sha256":sha(b)}
    return x,b,r
class Test(unittest.TestCase):
    def test_exact(self):self.assertEqual(compare_events(sample(),sample(),sample()),"UNIQUE_KEY")
    def test_differing_ids(self):
        a=sample();f=sample()
        for x in f:x["event_id"]+=10
        self.assertEqual(compare_events(a,a,f),"UNIQUE_KEY")
    def test_duplicates_exact_id(self):
        a=sample();a.append(dict(a[0],event_id=9));self.assertEqual(compare_events(a,a,a),"EXACT_EVENT_ID_KEY")
    def test_duplicates_ambiguous(self):
        a=sample();a.append(dict(a[0],event_id=9));f=copy.deepcopy(a);f[-1]["event_id"]=10
        with self.assertRaisesRegex(ValueError,"ambiguous"):compare_events(a,a,f)
    def test_identity_change(self):
        a=sample();f=sample();f[0]["x"]=2
        with self.assertRaises(ValueError):compare_events(a,a,f)
    def test_official_revision(self):
        a=sample();f=sample();f[0]["event_id"]=10
        with self.assertRaises(ValueError):compare_events(a,f,a)
    def test_duplicate_event_id(self):
        a=sample();a[1]["event_id"]=1
        with self.assertRaises(ValueError):identity_rows(a)
    def test_null_identity(self):
        a=sample();a[0]["player"]=None
        with self.assertRaises(ValueError):identity_rows(a)
    def test_fast_change_without_id(self):
        t={"id":2026020001,"home":"A","away":"B"};r={"game_id":None,"event_type":"CHANGE","home_abbr":"A","away_abbr":"B"}
        validate_fast_identity([r],t)
        with self.assertRaises(ValueError):validate_fast_identity([dict(r,event_type="SHOT")],t)
        with self.assertRaises(ValueError):validate_fast_identity([dict(r,game_id=2026020002)],t)
    def test_receipt_ok(self):
        x,b,r=fixture();self.assertEqual(len(verify_receipt(r,b,x)),3)
    def test_raw_tamper(self):
        x,b,r=fixture()
        with self.assertRaises(ValueError):verify_receipt(r,b+b" ",x)
    def test_stale_age(self):
        x,b,r=fixture();r["http_age"]="901"
        with self.assertRaises(ValueError):verify_receipt(r,b,x)
    def test_missing_date(self):
        x,b,r=fixture();r["http_date"]=None
        with self.assertRaises(ValueError):verify_receipt(r,b,x)
    def test_stale_date(self):
        x,b,r=fixture();r["http_date"]="Fri, 25 Dec 2026 09:44:59 GMT"
        with self.assertRaises(ValueError):verify_receipt(r,b,x)
    def test_wrong_team(self):
        x,b,r=fixture();x["home"]="C"
        with self.assertRaises(ValueError):verify_receipt(r,b,x)
    def test_not_off(self):
        import json
        x,b,r=fixture();j=json.loads(b);j["gameState"]="LIVE";b=canon(j);r.update(bytes=len(b),sha256=sha(b))
        with self.assertRaises(ValueError):verify_receipt(r,b,x)
    def test_age_absent(self):
        for v in (None,"0","900",0,900):
            self.assertEqual(age_value(v),None if v is None else int(v))
    def test_invalid_age(self):
        for v in ({},{"fake":0},[],True,False,0.0,1.5,-1,"-1","1.5","", " 0", "901",901):
            with self.subTest(v=v), self.assertRaises(ValueError):age_value(v)
    def test_legacy_age(self):
        self.assertIsNone(age_value({},True))
        for v in ({"fake":0},[],True,0.0):
            with self.subTest(v=v), self.assertRaises(ValueError):age_value(v,True)
    def test_legacy_pinned(self):
        self.assertTrue(receipt_mode({},LEGACY_RUN,LEGACY_HEAD))
        self.assertFalse(receipt_mode({"receipt_schema":SCHEMA},"other","other"))
        for r,run,head in [({},"other",LEGACY_HEAD),({},LEGACY_RUN,"other"),({"receipt_schema":None},LEGACY_RUN,LEGACY_HEAD)]:
            with self.assertRaises(ValueError):receipt_mode(r,run,head)
    def test_legacy_date_still_required(self):
        x,b,r=fixture();r["http_age"]={}
        self.assertEqual(len(verify_receipt(r,b,x,True)),3)
        r["http_date"]=None
        with self.assertRaises(ValueError):verify_receipt(r,b,x,True)
    def test_missing_age(self):
        x,b,r=fixture();del r["http_age"]
        with self.assertRaises(ValueError):verify_receipt(r,b,x)
if __name__=="__main__":unittest.main()
