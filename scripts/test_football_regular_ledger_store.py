import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from football_regular_admission import initial_ledger, proposed_reservation
from football_regular_ledger_store import read_verified_ledger, persist_regular, LEDGER
from test_football_regular_cycle import at, policy, account, event, ctx

def git(*args, cwd=None):
    return subprocess.run(["git",*args],cwd=cwd,check=True,capture_output=True,text=True).stdout.strip()

class RegularLedgerCAS(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.remote=self.root/"remote.git"
        self.checkout=self.root/"checkout"
        git("init","--bare",str(self.remote))
        git("clone",str(self.remote),str(self.checkout))
        self.oldcwd=Path.cwd()
        os.chdir(self.checkout)
        git("switch","-c","football-oddspapi-pilot")
        git("config","user.name","Offline test")
        git("config","user.email","offline@example.invalid")
        self.p=policy();self.before=initial_ledger(self.p)
        path=Path(LEDGER);path.parent.mkdir(parents=True)
        path.write_text(json.dumps(self.before))
        git("add",LEDGER);git("commit","-m","Synthetic reset ledger")
        git("push","origin","HEAD:refs/heads/football-oddspapi-pilot")
        self.proposal=proposed_reservation(at(),event(),ctx(),self.p,self.before,"100-1",True,account(self.p),at())
    def tearDown(self):
        os.chdir(self.oldcwd);self.tmp.cleanup()
    def test_roundtrip(self):
        self.assertEqual(read_verified_ledger(),self.before)
        self.assertTrue(persist_regular(self.before,self.proposal,self.p))
        self.assertEqual(read_verified_ledger(),self.proposal)
        self.assertEqual(json.loads(git("show","refs/heads/football-oddspapi-pilot:"+LEDGER,cwd=self.remote)),self.proposal)
    def test_stale_checkout_does_not_overwrite(self):
        other=self.root/"other"
        git("clone","-b","football-oddspapi-pilot",str(self.remote),str(other))
        (other/"note.txt").write_text("competing commit")
        git("add","note.txt",cwd=other)
        git("-c","user.name=Other","-c","user.email=other@example.invalid","commit","-m","Other",cwd=other)
        git("push","origin","HEAD:refs/heads/football-oddspapi-pilot",cwd=other)
        with self.assertRaisesRegex(RuntimeError,"stale_checkout"):
            persist_regular(self.before,self.proposal,self.p)
        self.assertEqual(json.loads(git("show","refs/heads/football-oddspapi-pilot:"+LEDGER,cwd=self.remote)),self.before)
    def test_wrong_branch(self):
        git("switch","-c","candidate")
        with self.assertRaisesRegex(RuntimeError,"wrong_branch"): persist_regular(self.before,self.proposal,self.p)
    def test_invalid_delta(self):
        bad=copy.deepcopy(self.proposal);bad["status"]="bad"
        with self.assertRaises(ValueError):persist_regular(self.before,bad,self.p)
        self.assertEqual(read_verified_ledger(),self.before)
    def test_dirty_checkout(self):
        Path("untracked").write_text("untracked")
        with self.assertRaisesRegex(RuntimeError,"dirty_checkout"):persist_regular(self.before,self.proposal,self.p)
    def test_duplicate_expected_rejected(self):
        self.assertTrue(persist_regular(self.before,self.proposal,self.p))
        with self.assertRaisesRegex(RuntimeError,"ledger_changed"):
            persist_regular(self.before,self.proposal,self.p)
