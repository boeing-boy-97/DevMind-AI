import os
def safe_path(base: str, rel: str) -> str:
    p = os.path.normpath(os.path.join(base, rel))
    assert p.startswith(os.path.abspath(base)), "path escape blocked"
    return p
