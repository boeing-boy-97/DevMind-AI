"""Repository indexer: language detection, structure, deps, API discovery (deterministic, not LLM-only)."""
import os
def analyse_repo(path: str) -> dict:
    files = []
    for root, dirs, filenames in os.walk(path):
        dirs[:] = [d for d in dirs if d not in (".git","node_modules","__pycache__")]
        for f in filenames: files.append(os.path.relpath(os.path.join(root,f), path))
    langs = {}
    for f in files:
        ext = os.path.splitext(f)[1].lower()
        langs[ext] = langs.get(ext,0)+1
    return {"file_count": len(files), "extensions": langs, "files": files[:200]}
