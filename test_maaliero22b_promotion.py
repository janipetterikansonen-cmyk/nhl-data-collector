"""Offline synthetic regression; no network, production archives, or API credits."""
import hashlib
import json
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch

from nhl_maaliero22b_archive import archive, read
from nhl_maaliero22b_promote import promote

class PromotionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/"archive"
        self.stage=Path(self.tmp.name)/"stage"
        (self.root/"imports").mkdir(parents=True)
        self.legacy=list(range(2026020001,2026020010))
        (self.root/"imports"/"Maaliero22B_lukitus_20261130.json").write_text(
            json.dumps({"games":[{"nhl_game_id":i} for i in self.legacy]}))
        self.now=datetime.now(timezone.utc)

    def put(self,gid,root,age=1,lead=60,staging=True):
        start=(self.now+timedelta(minutes=lead)).isoformat()
        return archive("locks",{"nhl_game_id":gid,
            "locked_utc":(self.now-timedelta(minutes=age)).isoformat(),
            "official_start_utc":start,"start_utc":start,"staging_only":staging},root)

    def seed(self,total):
        for i in range(total-9):
            self.put(2026021000+i,self.root,staging=False)

    def snapshot(self):
        return {p.relative_to(self.root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.root.rglob("*") if p.is_file()}

    def run_with(self,count,errors=()):
        with patch("nhl_maaliero22b_promote.approved",
                   return_value=([{"id":i} for i in range(count)],list(errors))) as audit:
            promote(self.stage,self.root)
            audit.assert_called_once_with(self.root)

    def test_archive_199_200_201_below_approved_target(self):
        # Crossing the former absolute archive cap must not prevent collection.
        self.seed(199)
        old=self.snapshot()
        for gid in (2026029001,2026029002,2026029003):
            self.put(gid,self.stage)
        self.run_with(177)
        self.assertEqual(len(list((self.root/"locks").glob("*.json")))+9,202)
        self.assertTrue(all(self.snapshot()[p]==h for p,h in old.items()))

    def test_actual_gap_200_archived_178_approved(self):
        self.seed(200)
        self.put(2026029001,self.stage)
        self.run_with(178)
        self.assertFalse(read("locks",2026029001,self.root)["staging_only"])

    def test_199_approved_continues(self):
        self.seed(201)
        self.put(2026029001,self.stage)
        self.run_with(199)
        self.assertTrue((self.root/"locks"/"2026029001.json").exists())

    def test_200_and_201_approved_stop_without_writes(self):
        self.seed(200)
        self.put(2026029001,self.stage)
        old=self.snapshot()
        for count in (200,201):
            self.run_with(count)
            self.assertEqual(old,self.snapshot())

    def test_audit_error_fails_closed_even_at_200(self):
        self.seed(200)
        self.put(2026029001,self.stage)
        old=self.snapshot()
        for count in (199,200):
            with self.assertRaisesRegex(ValueError,"Archive audit errors"):
                self.run_with(count,[{"error":"hash"}])
            self.assertEqual(old,self.snapshot())

    def test_duplicate_legacy_and_live_and_replay(self):
        self.seed(200)
        self.put(self.legacy[0],self.stage)
        self.put(2026021000,self.stage)
        self.put(2026029001,self.stage)
        old=self.snapshot()
        self.run_with(178)
        new=self.snapshot()
        self.assertEqual(set(new)-set(old),{"locks/2026029001.json"})
        self.assertTrue(all(new[p]==h for p,h in old.items()))
        self.run_with(178)
        self.assertEqual(new,self.snapshot())

    def test_stale_and_near_start_rejected(self):
        self.put(2026029001,self.stage,age=6)
        self.put(2026029002,self.stage,lead=10)
        self.put(2026029003,self.stage)
        self.run_with(127)
        self.assertEqual({p.stem for p in (self.root/"locks").glob("*.json")},{"2026029003"})

    def test_wrong_staging_fails_closed(self):
        self.put(2026029001,self.stage,staging=False)
        old=self.snapshot()
        with self.assertRaisesRegex(ValueError,"Invalid staging record"):
            self.run_with(127)
        self.assertEqual(old,self.snapshot())

    def test_corrupt_envelope_fails_closed(self):
        path=self.put(2026029001,self.stage)
        r=json.loads(path.read_text())
        r["record"]["start_utc"]="2027-01-01T00:00:00Z"
        path.write_text(json.dumps(r))
        old=self.snapshot()
        with self.assertRaisesRegex(ValueError,"Archive hash mismatch"):
            self.run_with(127)
        self.assertEqual(old,self.snapshot())

if __name__=="__main__":
    unittest.main()
