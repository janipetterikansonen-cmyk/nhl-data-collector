import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from football_shared_lock import SharedLock

class SharedLockTests(unittest.TestCase):
    def test_simultaneous_acquisition(self):
        lock=SharedLock()
        barrier=Barrier(2)
        def attempt(owner):
            barrier.wait(timeout=5)
            return lock.acquire(owner)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(attempt,["nhl-1","football-1"]))
        self.assertEqual(sum(results),1)

    def test_owner_only_release(self):
        lock=SharedLock()
        self.assertTrue(lock.acquire("nhl-1"))
        self.assertFalse(lock.release("football-1"))
        self.assertFalse(lock.acquire("football-1"))
        self.assertTrue(lock.release("nhl-1"))
        self.assertTrue(lock.acquire("football-1"))

    def test_no_automatic_takeover(self):
        lock=SharedLock()
        self.assertTrue(lock.acquire("nhl-1"))
        for _ in range(10):
            self.assertFalse(lock.acquire("football-1"))
        self.assertFalse(lock.release("nhl-2"))

    def test_invalid_owner(self):
        lock=SharedLock()
        with self.assertRaises(ValueError):
            lock.acquire("")
        self.assertFalse(lock.release(None))
