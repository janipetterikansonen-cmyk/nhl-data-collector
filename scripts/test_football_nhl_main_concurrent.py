import tempfile
import unittest
from pathlib import Path
from football_nhl_production_storage import persist_nhl
from test_football_nhl_actual_storage import git

class NHLMainConcurrentTests(unittest.TestCase):
    def test_stale_checkout_preserves_other_writer(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            remote=root/"remote.git"
            work=root/"work"
            other=root/"other"
            git(root,"init","--bare",str(remote))
            git(root,"clone",str(remote),str(work))
            git(work,"config","user.name","Offline test")
            git(work,"config","user.email","test@example.invalid")
            git(work,"checkout","-b","main")
            git(work,"commit","--allow-empty","-m","Initialize")
            git(work,"push","origin","HEAD:main")
            git(root,"clone","-b","main",str(remote),str(other))
            git(other,"config","user.name","Other writer")
            git(other,"config","user.email","other@example.invalid")
            (other/"other.json").write_text('{"other":true}')
            git(other,"add","other.json")
            git(other,"commit","-m","Other automation")
            git(other,"push","origin","HEAD:main")
            head=git(remote,"rev-parse","refs/heads/main")
            (work/"data").mkdir()
            report="data/NHL_report_20261211_120000_123_1.json"
            payload=b'{"success":false,"http_status":429}'
            (work/report).write_bytes(payload)
            with self.assertRaisesRegex(ValueError,"unsafe_checkout"):
                persist_nhl(work,[report],"123","1",True,target_branch="main")
            self.assertEqual(git(remote,"rev-parse","refs/heads/main"),head)
            self.assertEqual((work/report).read_bytes(),payload)
            self.assertEqual(git(work,"diff","--cached","--name-only"),"")
            git(work,"merge","--ff-only","FETCH_HEAD")
            self.assertTrue(persist_nhl(work,[report],"123","1",True,target_branch="main"))
            self.assertEqual(git(remote,"show","refs/heads/main:other.json"),'{"other":true}')
            self.assertEqual(git(remote,"show","refs/heads/main:"+report),payload.decode())
