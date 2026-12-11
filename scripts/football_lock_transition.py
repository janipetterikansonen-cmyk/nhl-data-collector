"""Pure lock state transitions for an append-only CAS backend."""
def transition(state, owner, action):
    if not isinstance(owner,str) or not owner:
        raise ValueError("invalid_owner")
    if set(state) != {"owner","generation"} or type(state["generation"]) is not int or state["generation"] < 0:
        raise ValueError("invalid_state")
    if action == "acquire" and state["owner"] is None:
        return {"owner":owner,"generation":state["generation"]+1}
    if action == "release" and state["owner"] == owner:
        return {"owner":None,"generation":state["generation"]+1}
    return None

def owner_id(run_id, attempt, job, nonce):
    parts=(run_id,attempt,job,nonce)
    if any(not isinstance(p,str) or not p or ":" in p for p in parts):
        raise ValueError("invalid_identity")
    return ":".join(parts)
