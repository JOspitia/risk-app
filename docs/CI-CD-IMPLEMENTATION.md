# CI/CD Implementation Guide — Risk-app

> **Scope: documentation only.** This file describes **how** to implement the continuous
> integration and delivery of this platform, adapted from a working reference that belongs to
> the same owner. No workflow file is created by this document: the workflows are written when
> the gate in [`CHECKLIST-PHASE-2.md`](../CHECKLIST-PHASE-2.md) (Gate 16) is closed, and each
> one carries its own evidence.
>
> - The reference is the repository `JOspitia/pharmacy`, with the workflows `ci.yml`,
>   `docker.yml`, `release.yml` and `deploy.yml`. Its practices are listed in section 16.1 of
>   the Phase 2 checklist.
> - **Everything written for this repository is written in English** (AGENTS.md 2.4). The
>   reference writes its workflow comments in its own language; the comments of the port are
>   translated, not copied.
> - The commands in this document are the ones the project already runs. The gates of
>   `CHECKLIST.md` remain the definition of "the build passes".

---

## 1. What exists today

| Item | State on 2026-12-06 |
|---|---|
| Workflows | **None.** The repository has no `.github/workflows` directory |
| Protected branch | `main` is **not** protected (`gh api repos/JOspitia/risk-app/branches/main/protection` returns "Branch not protected") |
| Deployment | Automatic from `main` to the hosting provider, which builds from source and triggers the production deployment |
| Image | The backend has a `Dockerfile` and a `docker-compose.yml`; the image is built on a workstation today |
| Documentation gate | The checker that validates the documentation **is not versioned**: it lives in the temporary directory of the machine that wrote it. It has to move into the repository before it can run in a pipeline |
| Contract gate | The OpenAPI snapshot exists in `backend/tests/contract/` and its test fails when the contract changes |

---

## 2. The four workflows

| Workflow | Trigger | Purpose |
|---|---|---|
| `ci.yml` | Every push and every pull request against `main` | Prove that the code is correct: suites, analysis, contract, design rules and documentation |
| `docker.yml` | Push and pull request, **filtered by path** | Prove that the image builds, without rebuilding it for a change that does not affect it |
| `release.yml` | A tag `v*` | Publish a version: image, release notes and smoke tests |
| `deploy.yml` | Manual, and on a push to `main` once the environments exist | Run the smoke tests against the deployed environment and, when there are environments, request the approval |

The hosting provider already deploys from `main`. The `deploy.yml` of this platform is **not**
a second deployment: it is the verification of that deployment.

---

## 3. `ci.yml` — the verification pipeline

### 3.1 The shape of the file

```yaml
name: CI

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true

jobs:
  backend:      # ...
  frontend:     # ...
  documentation: # ...
```

Three decisions come from the reference and are worth keeping:

- **The concurrency group cancels the run that is still in flight.** A second push makes the
  first one pointless, and the runner is not free.
- **The jobs are independent and run in parallel.** The backend does not wait for the frontend,
  because they share nothing.
- **Every job declares `timeout-minutes`.** Without it, a hung step holds a runner until the
  limit of the account.

### 3.2 The `backend` job

```yaml
  backend:
    name: Backend (Python)
    runs-on: ubuntu-latest
    timeout-minutes: 20

    defaults:
      run:
        working-directory: backend

    steps:
      - uses: actions/checkout@v5

      - name: Set up Python
        uses: astral-sh/setup-uv@v6
        with:
          python-version: '3.14.10'

      - name: Install the dependencies
        run: uv sync --frozen

      - name: Lint and format
        run: |
          uv run ruff check .
          uv run ruff format --check .
          uv run mypy app
          uv run lint-imports

      - name: Unit and contract tests
        run: uv run pytest -q

      # The integration suite needs a real Supabase: Auth, PostgREST and
      # Storage are part of what is being tested.
      - name: Start Supabase
        uses: supabase/setup-cli@v1
        with:
          version: latest

      - name: Start the local stack and apply the migrations
        run: |
          supabase start
          supabase db reset --local

      - name: Wait for the database
        run: ./scripts/wait-for-supabase.sh

      - name: Integration tests
        run: uv run pytest tests/integration -q
        env:
          SUPABASE_URL: ${{ env.SUPABASE_URL }}
          SUPABASE_ANON_KEY: ${{ env.SUPABASE_ANON_KEY }}
          SUPABASE_SERVICE_ROLE_KEY: ${{ env.SUPABASE_SERVICE_ROLE_KEY }}
          SUPABASE_JWT_SECRET: ${{ env.SUPABASE_JWT_SECRET }}

      - name: Diagnostics when the job fails
        if: failure()
        run: ./scripts/ci-diagnostics.sh
```

Three details are not optional:

1. **`uv sync --frozen`** installs the locked versions and fails when the lock file does not
   match `pyproject.toml`. The versions are exact by decision (ADR-27), and the pipeline must
   not be the place where they move.
2. **The integration suite runs against a real stack, never against a substitute.** The
   isolation guarantees are properties of the row level security of Postgres and of the real
   Auth service; a substitute would prove nothing.
3. **The diagnostics step runs when the job fails**, and every command inside it has its own
   timeout. A diagnostic that hangs hides the original error and turns a failure of thirty
   seconds into one of fifteen minutes.

### 3.3 Waiting for the database

The reference waits for SQL Server with a bounded loop before it runs anything. The same shape
applies here, and it is the difference between "the suite failed" and "the database was not
ready yet". The script belongs in the repository (`backend/scripts/wait-for-supabase.sh`), so
that it is versioned and reviewed:

```bash
#!/usr/bin/env bash
# Waits for the local stack to answer before the integration suite runs.
# Every attempt has its own timeout: a socket that accepts the connection
# but does not answer must not hang the job.
set -euo pipefail

ATTEMPTS="${ATTEMPTS:-30}"
URL="${SUPABASE_URL:-http://127.0.0.1:54321}"

for attempt in $(seq 1 "$ATTEMPTS"); do
  if curl -s --max-time 10 -o /dev/null "${URL}/auth/v1/health"; then
    echo "The stack answered (attempt ${attempt})"
    exit 0
  fi
  echo "Waiting for the stack... attempt ${attempt}"
  sleep 2
done

echo "The stack did not answer in time"
exit 1
```

### 3.4 The keys of the ephemeral stack

The keys of the local stack are not secrets: they are created and destroyed by the job. Even
so, the pipeline does not print them, because a log is a place where a key ends up by
accident. The pattern is to capture the output without echoing it:

```bash
# The command is written in the log; its output is not printed.
eval "$(supabase status -o env)"
```

The job must not run with `set -x` in that step: the trace would show the expanded values.

### 3.5 The `frontend` job

```yaml
  frontend:
    name: Frontend (Vue)
    runs-on: ubuntu-latest
    timeout-minutes: 15

    defaults:
      run:
        working-directory: frontend

    steps:
      - uses: actions/checkout@v5

      - name: Set up Node
        uses: actions/setup-node@v5
        with:
          node-version: '24'
          cache: npm
          cache-dependency-path: frontend/package-lock.json

      - name: Install the dependencies
        # The peer dependency of openapi-typescript declares TypeScript 5 and the
        # project uses 6, so the legacy peer resolution is required here too.
        run: npm ci --legacy-peer-deps

      - name: Type check
        run: npm run typecheck

      - name: Lint
        run: npm run lint

      - name: Verify the design rules
        run: npm run verify:design

      - name: Tests
        run: npm run test

      - name: Build
        run: npm run build

      - name: Diagnostics when the job fails
        if: failure()
        run: |
          node --version || true
          ls node_modules 2>/dev/null | wc -l | xargs echo "packages in node_modules:"
```

The cache of the runner is declared with `cache-dependency-path`, because the lock file is not
in the root of the repository.

### 3.6 The `documentation` job

```yaml
  documentation:
    name: Documentation and contract
    runs-on: ubuntu-latest
    timeout-minutes: 10

    steps:
      - uses: actions/checkout@v5

      - uses: astral-sh/setup-uv@v6
        with:
          python-version: '3.14.10'

      - name: Install the dependencies
        working-directory: backend
        run: uv sync --frozen

      - name: The documentation checker
        run: python scripts/verificar_docs.py .

      - name: The OpenAPI contract
        working-directory: backend
        run: uv run pytest tests/contract -q
```

**Prerequisite.** The checker of the documentation is currently outside the repository. It has
to be versioned (for example as `scripts/verificar_docs.py`) before this job can exist,
because a gate that only runs on one machine is not a gate.

---

## 4. `docker.yml` — the image, only when it is affected

```yaml
name: Docker

on:
  push:
    branches: [main]
    paths:
      - 'backend/Dockerfile'
      - 'backend/pyproject.toml'
      - 'backend/uv.lock'
      - 'docker-compose.yml'
  pull_request:
    branches: [main]
    paths:
      - 'backend/Dockerfile'
      - 'backend/pyproject.toml'
      - 'backend/uv.lock'
      - 'docker-compose.yml'

concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true

jobs:
  build:
    runs-on: ubuntu-latest
    timeout-minutes: 25
    steps:
      - uses: actions/checkout@v5

      - name: Validate the orchestration file
        run: docker compose config --quiet

      - uses: docker/setup-buildx-action@v3

      - name: Build the image of the backend
        uses: docker/build-push-action@v6
        with:
          context: ./backend
          push: false
          tags: risk-app-backend:${{ github.sha }}
          cache-from: type=gha
          cache-to: type=gha,mode=max
```

The **path filter** is the point of this workflow: a change in a test or in a document does
not touch the image, so it does not rebuild it. The cache of the runner keeps the layers
between runs, so a change that does not touch the dependencies does not rebuild them either.
And `push: false`: this workflow validates that the image builds; the publication belongs to
the release.

---

## 5. `release.yml` — a published version

```yaml
name: Release

on:
  push:
    tags:
      - 'v*'

# The token is read-only by default. Without this block, the publication of
# the image and the creation of the release fail. Only what is needed is
# declared.
permissions:
  contents: write
  packages: write

jobs:
  release:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    steps:
      - uses: actions/checkout@v5

      - uses: docker/setup-buildx-action@v3

      - name: Build the image
        uses: docker/build-push-action@v6
        with:
          context: ./backend
          push: true
          tags: |
            ghcr.io/${{ github.repository }}/backend:${{ github.ref_name }}
            ghcr.io/${{ github.repository }}/backend:latest
          cache-from: type=gha
          cache-to: type=gha,mode=max

      - name: Smoke tests against the deployed environment
        run: ./scripts/smoke-production.sh

      - name: Create the release
        uses: softprops/action-gh-release@v2
        with:
          generate_release_notes: true
```

The reference raises the whole stack and checks it locally before it publishes. Here the
deployment is on a serverless platform, so the equivalent is the smoke test of section 6
against the deployed alias.

---

## 6. `deploy.yml` — the smoke tests of the deployment

The hosting provider deploys from `main` on its own. What the pipeline adds is the
verification of that deployment, and the approval when there is an environment to approve.

### 6.1 A prerequisite that the probes need

The liveness probe is `/health` and the readiness probe is `/ready`, **at the root of the
application**. The `backend/vercel.json` of this project rewrites every path that is not under
`/api/v1/` to the application shell, so in production `/health` answers with the shell and
not with the payload of the probe. The consequence for the pipeline is concrete: the smoke
test cannot assert on `/health` until the rewrite sends it to the function:

```json
{
  "rewrites": [
    { "source": "/api/v1/(.*)", "destination": "/api" },
    { "source": "/health", "destination": "/api" },
    { "source": "/ready", "destination": "/api" },
    { "source": "/(.*)", "destination": "/index.html" }
  ]
}
```

Until that rewrite exists, the smoke test of the production environment asserts on the paths
that do reach the API: the root answers `200` and a protected route answers `401` without a
session. That proves the application is served and that the API answers, but it does not
prove that the database answers; only `/ready` proves that.

### 6.2 The smoke test

```bash
#!/usr/bin/env bash
# Verifies a deployed environment. Every call has its own timeout: against a
# host that accepts the connection but does not answer, the script would
# hang and the timeout of the job would be the only brake.
set -euo pipefail

BASE_URL="${1:?the base url of the deployment is required}"

for attempt in $(seq 1 30); do
  code=$(curl -s --max-time 10 -o /dev/null -w '%{http_code}' "${BASE_URL}/" || echo '000')
  if [ "${code}" = "200" ]; then
    echo "The application answers (attempt ${attempt})"
    break
  fi
  if [ "${attempt}" = "30" ]; then
    echo "The application did not answer in time"
    exit 1
  fi
  echo "Waiting for the application... attempt ${attempt}"
  sleep 10
done

# The API answers, and it refuses a request without a session.
code=$(curl -s --max-time 10 -o /dev/null -w '%{http_code}' "${BASE_URL}/api/v1/templates")
if [ "${code}" != "401" ]; then
  echo "A protected route answered ${code} instead of 401"
  exit 1
fi

# The readiness probe proves that the database answers. It only reaches the
# application when the rewrite of section 6.1 exists.
code=$(curl -s --max-time 10 -o /dev/null -w '%{http_code}' "${BASE_URL}/ready")
if [ "${code}" = "200" ]; then
  echo "The readiness probe answers"
else
  echo "The readiness probe answered ${code}: the database did not answer"
  exit 1
fi

echo "Smoke tests OK"
```

### 6.3 The approval and the trace

- Each target has an **environment**, so the production deployment requires an approval. The
  reference declares `staging` and `production`; here the same applies to the preview and the
  production of the hosting provider.
- Before the deployment, the job **shows the version and the changes** since the last
  production deployment, so the approver knows what is being published.

---

## 7. Order of work

| Step | Work | Done when |
|---|---|---|
| 1 | Version the documentation checker in `scripts/` | The file exists in the repository and the local command points to it |
| 2 | Write `ci.yml` with the `backend` job: lint, format, types, contract and unit tests | A push runs the pipeline and the job is green |
| 3 | Add the integration suite with the local stack and the bounded wait | The integration suite runs in the pipeline, not only on a workstation |
| 4 | Write the `frontend` job: type check, lint, design rules, tests and build | The job is green |
| 5 | Write the `documentation` job | The checker reports no finding in the pipeline |
| 6 | Protect `main` and add the `CODEOWNERS` file | A pull request cannot be merged without the status and a review |
| 7 | Write `docker.yml` with the path filter | A change in a test does not rebuild the image |
| 8 | Decide the rewrite of the probes in `backend/vercel.json` | `/ready` answers with the payload of the probe in production |
| 9 | Write `deploy.yml` with the smoke tests | A deployment is verified automatically |
| 10 | Write `release.yml` with the tag trigger and the minimal permissions | A tag publishes an image and a release |

---

## 8. What this does not cover

These items are in the Phase 2 checklist and are not solved by the four workflows:

| Item | Where it is |
|---|---|
| Automatic dependency updates | Gate 16 and Gate 17 |
| The `CODEOWNERS` file and the template of the pull request | Gate 16 (the reference has neither) |
| A vulnerability scan of the dependencies | Gate 17 |
| The bill of materials and the licence inventory | Gate 17 |
| The alerts, the metrics and the incident process | Gate 19 |
| The rehearsal of the restore | Gate 21 |

---

## 9. References

- [`CHECKLIST-PHASE-2.md`](../CHECKLIST-PHASE-2.md) — Gate 16 and its reference implementation
- [`CHECKLIST.md`](../CHECKLIST.md) — the gates of the first phase
- [`docs/STARTUP.md`](STARTUP.md) — the commands and the versions of the stack
- [`docs/DEMO-DEPLOYMENT-PLAN.md`](DEMO-DEPLOYMENT-PLAN.md) — the deployment procedure of the cloud project
- [`docs/CLOUD-DATABASE-OPERATIONS.md`](CLOUD-DATABASE-OPERATIONS.md) — the operations of the cloud database
- `AGENTS.md` section 5 — the exact commands of the project
- The reference implementation: the workflows `ci.yml`, `docker.yml`, `release.yml` and
  `deploy.yml` of the repository `JOspitia/pharmacy`
