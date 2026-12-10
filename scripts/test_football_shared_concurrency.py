"""Offline model of GitHub's single-running/single-pending concurrency policy.
Not a live GitHub scheduler test; no network or credentials.
"""
import unittest

class Scheduler:
    def __init__(self):
        self.running = None
        self.pending = None
        self.cancelled = []
        self.completed = []

    def submit(self, job):
        if self.running is None:
            self.running = job
        else:
            if self.pending is not None:
                self.cancelled.append(self.pending)
            self.pending = job

    def finish(self):
        if self.running is None:
            raise RuntimeError("no_running_job")
        self.completed.append(self.running)
        self.running, self.pending = self.pending, None

class SharedConcurrencyTests(unittest.TestCase):
    def test_two_jobs_serialized(self):
        s = Scheduler()
        s.submit("NHL")
        s.submit("football")
        self.assertEqual(s.running, "NHL")
        self.assertEqual(s.pending, "football")
        s.finish()
        self.assertEqual(s.running, "football")
        s.finish()
        self.assertEqual(s.completed, ["NHL", "football"])

    def test_pending_nhl_can_be_replaced(self):
        s = Scheduler()
        s.submit("NHL-1")
        s.submit("NHL-2")
        s.submit("football")
        self.assertEqual(s.cancelled, ["NHL-2"])
        self.assertEqual(s.running, "NHL-1")
        s.finish()
        self.assertEqual(s.running, "football")

    def test_pending_football_can_be_replaced(self):
        s = Scheduler()
        s.submit("NHL-1")
        s.submit("football")
        s.submit("NHL-2")
        self.assertEqual(s.cancelled, ["football"])
        s.finish()
        self.assertEqual(s.running, "NHL-2")

if __name__ == "__main__":
    unittest.main()
