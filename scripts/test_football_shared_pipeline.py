import unittest
from threading import Lock, Event
from concurrent.futures import ThreadPoolExecutor
from football_lock_runner import run_locked

class Backend:
    def __init__(self):
        self.guard=Lock()
        self.state={"owner":None,"generation":0}
    def read(self):
        with self.guard:
            return self.state["generation"],dict(self.state)
    def compare_and_set(self,version,proposed):
        with self.guard:
            if version!=self.state["generation"]:
                return False
            self.state=dict(proposed)
            return True

class PipelineTests(unittest.TestCase):
    def test_nhl_running_blocks_football_then_allows_next(self):
        b=Backend()
        entered,finish=Event(),Event()
        calls=[]
        def nhl():
            calls.append("nhl")
            entered.set()
            if not finish.wait(5):
                raise TimeoutError
        with ThreadPoolExecutor(2) as pool:
            future=pool.submit(run_locked,b,"nhl-1",nhl)
            try:
                self.assertTrue(entered.wait(5))
                self.assertEqual(run_locked(b,"football-1",lambda:calls.append("football")),(False,"lock_unavailable"))
            finally:
                finish.set()
            self.assertEqual(future.result(timeout=5),(True,"completed"))
        self.assertEqual(run_locked(b,"football-2",lambda:calls.append("football")),(True,"completed"))
        self.assertEqual(calls,["nhl","football"])
        self.assertEqual(b.read()[1],{"owner":None,"generation":4})

    def test_uncertain_work_blocks_both(self):
        b=Backend()
        def fail():
            raise TimeoutError
        self.assertEqual(run_locked(b,"football-1",fail),(False,"work_failed_lock_retained"))
        self.assertEqual(run_locked(b,"nhl-1",lambda:self.fail("must not collect")),(False,"lock_unavailable"))
        self.assertEqual(b.read()[1]["owner"],"football-1")
