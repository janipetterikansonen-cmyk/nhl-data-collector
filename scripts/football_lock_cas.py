"""CAS protocol using an injected backend; no production network access."""
from football_lock_transition import transition

def change(backend, owner, action):
    try:
        version, state = backend.read()
        proposed = transition(state, owner, action)
        if proposed is None:
            return False
        return backend.compare_and_set(version, proposed) is True
    except Exception:
        # Unknown outcome must not authorize collection or another write.
        return False
