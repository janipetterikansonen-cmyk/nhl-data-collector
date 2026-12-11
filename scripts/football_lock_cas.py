"""CAS protocol with explicit uncertainty classification."""
from football_lock_transition import transition

def change_status(backend, owner, action):
    try:
        version, state = backend.read()
        proposed = transition(state, owner, action)
        if proposed is None:
            return "denied"
        if backend.compare_and_set(version, proposed) is True:
            return "confirmed"
        return "uncertain"
    except Exception:
        return "uncertain"

def change(backend, owner, action):
    return change_status(backend, owner, action) == "confirmed"
