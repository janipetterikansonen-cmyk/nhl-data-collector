import json
import tempfile
import unittest
import os
from pathlib import Path
from datetime import date,datetime,timezone
from unittest.mock import patch
import football_ledger_store as store

class LedgerReadbackTests(unittest.TestCase):
    def test_remote_content_mismatch(self):
        old=Path.cwd()
        with tempfile.TemporaryDirectory() as d:
            try:
                os.chdir(d)
                p=Path(store.LEDGER)
                p.parent.mkdir(parents=True)
                initial={"cycle_start":"2026-11-27","baseline_reserved":11,"reservations":[]}
                p.write_text(json.dumps(initial))
                def git(*args):
                    if args[0]=="status": return ""
                    if args[0]=="rev-parse":
                        return "new" if p.read_text().find("test-1")>=0 else "old"
                    if args[0]=="ls-remote": return "new refs/heads/"+store.BRANCH
                    if args[0]=="show": return json.dumps(initial)
                    return ""
                with patch.object(store,"git",side_effect=git):
                    with self.assertRaisesRegex(RuntimeError,"reservation_readback_mismatch"):
                        store.persist_reservation(date(2026,11,27),"test-1",datetime(2026,12,11,tzinfo=timezone.utc),11)
            finally:
                os.chdir(old)
