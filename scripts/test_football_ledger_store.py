import json
import os
import tempfile
import unittest
from pathlib import Path
from datetime import date, datetime, timezone
from football_ledger_store import git, persist_reservation, BRANCH, LEDGER

class StoreTests(unittest.TestCase):
    def test_persistence_and_stale_checkout(self):
        old = os.getcwd()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            try:
                git("init","--bare",str(root/"remote.git"))
                git("clone",str(root/"remote.git"),str(root/"work"))
                os.chdir(root/"work")
                git("checkout","-b",BRANCH)
                git("config","user.name","Offline Test")
                git("config","user.email","test@example.invalid")
                path=Path(LEDGER)
                path.parent.mkdir(parents=True)
                start=date(2026,11,27)
                now=datetime(2026,12,9,tzinfo=timezone.utc)
                path.write_text(json.dumps({"cycle_start":start.isoformat(),"baseline_reserved":11,"reservations":[]}))
                git("add",LEDGER)
                git("commit","-m","Initial ledger")
                git("push","origin","HEAD:refs/heads/"+BRANCH)
                base=git("rev-parse","HEAD")
                commit=persist_reservation(start,"test-1",now,11)
                self.assertEqual(git("ls-remote","origin","refs/heads/"+BRANCH).split()[0],commit)
                self.assertEqual(len(json.loads(path.read_text())["reservations"]),1)
                with self.assertRaises(RuntimeError):
                    persist_reservation(start,"test-2",now,11)
                git("reset","--hard",base)
                with self.assertRaises(RuntimeError):
                    persist_reservation(start,"test-3",now,11)
                self.assertEqual(git("ls-remote","origin","refs/heads/"+BRANCH).split()[0],commit)
            finally:
                os.chdir(old)
