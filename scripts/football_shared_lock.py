"""Offline lock protocol model, not a production distributed lock."""
from threading import Lock

class SharedLock:
    def __init__(self):
        self._guard = Lock()
        self._owner = None

    def acquire(self, owner):
        if not isinstance(owner, str) or not owner:
            raise ValueError("invalid_owner")
        with self._guard:
            if self._owner is not None:
                return False
            self._owner = owner
            return True

    def release(self, owner):
        with self._guard:
            if self._owner is None or self._owner != owner:
                return False
            self._owner = None
            return True
