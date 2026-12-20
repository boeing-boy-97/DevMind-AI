# Mode A — Building New Software

Mode A turns a short description into a **runnable project**, verified before it is handed over.

```
description → spec → generate → write → git init → compile → run its own tests → security scan → (optional) publish
```

## Why deterministic generation

Free-form "write me an app" output is slow, inconsistent and usually does not run.
DevMind splits the work:

| Step | Who | Why |
|---|---|---|
| Choose features/resources | keywords + optional model | small, testable decision |
| Emit files | deterministic templates (`packages/scaffold`) | compiles, passes tests, explainable |
| Verify | sandbox (`compileall` + pytest + scanner) | evidence, not vibes |
| Evolve | coding/debugging agents | targeted patches with re-verification |

## Spec

```python
ScaffoldSpec(name="Invoice App", description="…", features=["auth", "crud", "tests", "docker", "ci"],
             resources=["invoice", "customer"])
```

Known features: `auth`, `crud`, `billing`, `tests`, `docker`, `ci`, `sqlite`, `docs`.
Unsupported features are dropped rather than silently half-implemented.

## Generated project

```
backend/app/main.py      FastAPI: health, meta, CRUD per resource, optional JWT auth
backend/tests/test_api.py lifecycle, validation, auth tests
backend/requirements.txt
frontend/app/page.tsx    Next.js UI wired to the API
frontend/package.json    + tsconfig, layout, next.config
pytest.ini               pythonpath=backend
README.md · .env.example · .gitignore
docker-compose.yml · backend/Dockerfile   (if `docker`)
.github/workflows/ci.yml                  (if `ci`)
```

## Verification contract

The build is `COMPLETED` only when **all** hold:

1. every backend module compiles (`python -m compileall`)
2. the generated pytest suite passes (run in the sandbox)
3. the security scan has zero critical/high findings

Otherwise the build is `BLOCKED` and the failing step is reported.

> This contract already paid off: the generated tests caught a missing `base64`
> import in the auth template during development — the template was fixed, not the test.

## Publishing

`publish: true` creates a **private** GitHub repository and pushes the initial commit.
Without `GITHUB_TOKEN` the publish step returns a clearly-marked simulation.
Generated projects live under `var/builds/<build_id>/` (git-ignored) and are browsable
in the Build Studio file tree with a Monaco editor.
