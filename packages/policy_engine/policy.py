"""Policy engine: L1 autonomous, L2 controlled, L3 approval-required."""
def check(action: str, level: int, approved: bool = False) -> dict:
    if level == 1: return {"allowed": True}
    if level == 2: return {"allowed": True, "policy": "workspace"}
    return {"allowed": approved, "requires_approval": not approved}
