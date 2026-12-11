import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from football_git_lock_backend import GitBackend, REF
from football_nhl_actual_rehearsal import rehearse
from football_nhl_lock_adapter import rehearse_nhl
from football_locked_collection import collect_locked
import football_guarded_pilot as guard
from test_football_nhl_actual_rehearsal import SOURCE
from test_football_nhl_actual_storage import git

class ActualJointTests(unittest.TestCase):
    def test_failed_nhl_persistence_blocks_football_entrypoint(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            remote=root/"remote.git"
            work=root/"work"
            other=root/"other"
            git(root,"init","--bare",str(remote))
            git(root,"clone",str(remote),str(work))
            git(work,"config","user.name","Offline test")
            git(work,"config","user.email","test@example.invalid")
            (work/"lock-state.json").write_text('{"owner":null,"generation":0}')
            git(work,"add","lock-state.json")
            git(work,"commit","-m","Initialize lock")
            git(work,"push","origin","HEAD:"+REF)
            git(root,"clone","--branch",REF.split("/")[-1],str(remote),str(other))
            n=GitBackend(work)
            f=GitBackend(other)
            response=Mock(status_code=200)
            response.json.return_value=[{"fixtureId":"synthetic"}]
            def collect():
                self.assertEqual(n.read()[1]["owner"],"nhl")
                return rehearse(SOURCE,work,response)["success"]
            with patch("builtins.print"):
                self.assertEqual(rehearse_nhl(n,"nhl",collect,lambda:False),(False,"work_failed_lock_retained"))
            with patch.object(guard,"preflight") as preflight, patch.object(guard,"priority_check") as priority:
                self.assertEqual(collect_locked(f,"football",other,guard.execute,Mock()),(False,"lock_unavailable"))
                preflight.assert_not_called()
                priority.assert_not_called()
            self.assertEqual(f.read()[1],{"owner":"nhl","generation":1})
