# Risk-app

> A private document analysis platform. A user uploads a confidential PDF, the browser extracts
> and analyzes its text with a local LLM, the API validates and persists the result, and the
> organization manages the resulting risks.

This README explains **how the application works today**. It is the entry point for anyone who
needs to run, review, or extend the system. The normative documents live in `docs/`, `SKILL.md`,
`CHECKLIST.md`, and `AGENTS.md`; section 14 maps them.

- **Project language:** English, with no exceptions (ADR-74). No path is excluded.
- **Architecture decisions:** recorded as ADRs in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## 1. The idea in one paragraph

The document is the input, not the asset. The browser turns a PDF into text, splits it into
chunks sized for the model's context window, analyzes each chunk with a model running on the
user's own device, and consolidates the partial results into an executive summary plus a list
of risks. Only the **validated result** reaches the server. The original file is archived in a
private bucket so it can be downloaded or reanalyzed later, and the extracted risks become
managed records: status, owner, target date, follow-ups, acceptances, and exports.

```text
Browser (Web Worker)                          Server
-------------------                          ------
PDF -> pdf.js text -> cleanup -> chunks
        |
        v
  Map: analyze each chunk  ->  risks + partial summary
        |
        v
  Reduce: hierarchical consolidation -> executive summary
        |
        v
  POST /api/v1/documents/{id}/analysis  ->  validate against the template schema
                                              |
                                              v
                                       persist atomically (Postgres + RLS)
                                              |
                                              v
                              results, risks, jobs, and audit records
```

The PDF never passes through the API. It goes from the browser straight to private storage
using the session JWT, and the server stores metadata and results, never the file or its text.

---

## 2. The analysis pipeline, step by step

### 2.1 Engine configuration (`/model`)

Before analyzing, the user configures the engine. Configuration is scoped to a **user** or to
the **organization**, and the organization scope requires a permission.

| Parameter | Meaning |
|---|---|
| `model` | The WebLLM model to run, from the catalog served by the API |
| `execution_mode` | Only `browser_local` exists in v1; any other value is rejected |
| `context_window` | A property of the model, not a free global parameter |
| `overlap_pages` | Pages repeated between consecutive chunks |
| `chunk_size_pages` | **Derived** from the context window, never supplied by the client |
| `temperature` | Low by default, because the task is structured extraction |

Chunk size is derived because a chunk that does not fit the context window does not fail with a
clear error: the model simply returns unusable output.

### 2.2 Device capability and model download

The model runs in the browser, so the **browser** decides what may fit. The application detects
WebGPU and estimates available memory, then **suggests** a model. The suggestion is never
applied automatically: the user chooses. A model larger than the strict limit of 3072 MB is not
offered, and a model that may not fit is saved with a warning instead of being rejected.

The download is explicit: a consent dialog enables persistent storage, and the weights are kept
in Cache API / IndexedDB so the next session does not download them again. The user can clear
that data at any time.

### 2.3 Upload and archiving (`/documents/new`)

The user selects a PDF from their device. The browser records its metadata (name, size, page
count, SHA-256 hash) and the API registers the document. The file is then uploaded **directly**
to the private `documents` bucket with the session JWT, so RLS decides whether the upload is
allowed. The limit is 50 MB. Downloads use a one-hour signed URL issued by the API only when
the caller holds `files.download`.

### 2.4 ETL and chunking

A Web Worker extracts the text with pdf.js, removes repeated headers and footers, and splits
the document into chunks using the derived chunk size and the configured overlap.

### 2.5 Map and Reduce

- **Map.** Each chunk is analyzed independently and produces its own risks and a partial
  summary. Independence keeps each call inside the model's context window.
- **Reduce.** The partial summaries are consolidated into the document's executive summary.
  Reduce is **hierarchical**: with the default chunk size a long document produces dozens of
  partial summaries that do not fit one context window, so they are reduced in batches and the
  intermediate results are reduced again.

The result follows one fixed contract: our wrapper (`key`, `title`, `description`, `evidence`,
`confidence`) plus `data`, which belongs to the extraction template. See
[`docs/ANALYSIS-RESULT-CONTRACT.md`](docs/ANALYSIS-RESULT-CONTRACT.md).

### 2.6 Validation and persistence

The frontend sends the result to `POST /api/v1/documents/{document_id}/analysis`. The API
validates it against the active template schema, rejects an invalid result with an explicit
error, and persists everything in **one atomic operation** through a PostgreSQL function. The
database stores the summaries, the executive summary, the blocks, and the risks.

### 2.7 Progress, activities, and resume

Analysis progress is reported to the server and stored in `jobs` and `job_activities`: current
step, monotonic percentage, and elapsed time calculated by the server. If the user closes the
tab, the job is marked `interrupted` and the analysis can be resumed without manual
intervention.

### 2.8 Working offline

The archived PDF, the active template, and the effective configuration can be prepared while
online and stored in IndexedDB, so the analysis can run without a network. The result is kept
in a durable outbox per user and document, and forwarded when the connection returns. The
server may reject a resubmission when the template is no longer active; in that case the
outbox entry is preserved. A service worker caches the shell and static resources in production
builds only. The cached data is not additionally encrypted, and the interface says so.

### 2.9 The alternative inference path

The only engine in v1 is the browser model. An opt-in path exists for local testing only: with
`DEEPSEEK_API_KEY` set, the backend exposes `POST /api/v1/inference/deepseek` and document text
**does** leave the project. Leaving the variable empty keeps the private mode. This path is
never enabled silently.

---

## 3. What a user can do

| Screen | Route | Permission | What it is for |
|---|---|---|---|
| Home | `/` | session | Portfolio overview |
| Sign in | `/login` | public | Supabase Auth sign-in |
| Change password | `/change-password` | session | Mandatory credential change |
| Documents | `/documents` | session | List, filter by status and scope |
| New document | `/documents/new` | `documents.analyze` | Register a PDF and archive it |
| Document detail | `/documents/:id` | session | Metadata, result, download, delete |
| Analysis | `/documents/:id/analysis` | `documents.analyze` | Run the pipeline |
| Reanalysis | `/documents/:id/reanalysis` | `documents.analyze` | Reanalyze with the current template |
| Jobs | `/jobs` | `documents.view` | Progress and activity list |
| Summary | `/reports` | `documents.view` | Attention inbox and portfolio indicators |
| Portfolio summary | `/portfolio-summary` | `documents.view` | Status breakdown |
| All vulnerabilities | `/risks` | `documents.view` | Searchable list by pentest |
| Follow-ups | `/follow-ups` | `documents.view` | Pending follow-up queue |
| Acceptances | `/acceptances` | `documents.view` | Accepted risks |
| Reports | `/vulnerability/reports` | `documents.view` | Export to Excel, JSON, or CSV |
| Engine configuration | `/model` | `model_configuration.view` | Model and parameters |
| Templates | `/templates` | `templates.view` | Extraction template list |
| Template editor | `/templates/:id` | `templates.edit` | Create, version, activate, deactivate |
| Organization | `/organization` | `organization.manage` | Organization settings and audit log |
| Users | `/users` | `users.manage` | Create, edit, deactivate, resend credentials |

The router hides what the user may not see, but it is **not** the authority: every use case
checks the permission again and denies a missing one.

---

## 4. Risk management

An extracted risk is not read-only. Each report groups the vulnerabilities of a service and
version, and each vulnerability has a lifecycle:

- **Status, owner, target date, and acceptance decision**, with an append-only history that
  keeps the actor's display name, the date, and the note.
- **Follow-ups per vulnerability** and **follow-ups per pentest**, which can select one or more
  vulnerabilities and optionally send an email.
- **Response PDFs** attached to a pentest or to a vulnerability, stored in the private
  `responses` bucket.
- **Pentest metadata** (service, version, evaluation name, default owner, report date, due
  date) editable without changing individual owners.
- **Exports** in Excel, JSON, or CSV, limited to the data the account can see.

---

## 5. Roles and permissions

The matrix lives in data, not in code, so adding a permission does not require a redeployment.
The database seeds three roles and fifteen permissions.

| Permission | Administrator | Analyst | Auditor |
|---|---|---|---|
| `analyses.view_all` | yes | yes | yes |
| `audit_log.view` | yes | no | yes |
| `documents.analyze` | yes | yes | no |
| `documents.delete` | yes | yes | no |
| `documents.share` | yes | yes | no |
| `documents.view` | yes | yes | yes |
| `files.delete` | yes | yes | no |
| `files.download` | yes | yes | yes |
| `model_configuration.edit` | yes | yes | no |
| `model_configuration.view` | yes | yes | yes |
| `organization.manage` | yes | no | no |
| `risks.manage` | yes | yes | no |
| `templates.edit` | yes | no | no |
| `templates.view` | yes | yes | yes |
| `users.manage` | yes | no | no |

Identity is Supabase Auth: there is no custom token endpoint and no sessions table. Sessions
can be revoked, and a user who must change their password cannot reach any other screen.

---

## 6. Extraction templates

The fields extracted from a risk are **not** fixed columns. They live in JSONB columns governed
by an extraction template, so new questions or fields can be added from the console without
changing code or migrating the database.

A template has an instruction, a JSON schema, and versions. A version can be activated or
deactivated; a template with no active version makes analysis fail with an explicit error
instead of silently falling back to the system template. The database seeds one system
template, `Generic v1`.

---

## 7. Reanalysis

When the template changes, an archived document can be reanalyzed **without uploading the file
again**. The API reports whether reanalysis is possible and why, runs it against the current
template, and exposes a comparison between the previous and the new analysis: which fields were
detected before, which are new, which disappeared, and which risks persisted or changed.

---

## 8. Architecture

The backend is hexagonal:

```text
backend/app/
  domain/        entities, value objects, ports, pure rules, errors
  application/   use cases, DTOs, audit context
  adapters/      http/ supabase/ llm/ etl/ storage/ queue/
  worker/        queue consumer
```

- The **domain** imports nothing from the application, the adapters, or a framework. Four
  import-linter contracts enforce this, and CI fails when one breaks.
- **Use cases** do not know HTTP. They return DTOs, open the transaction, and check
  permissions and organization membership.
- **Adapters** implement the ports. Data access goes over HTTP (PostgREST and RPC functions),
  never over a TCP connection to Postgres, so the API runs on a function platform.
- **RLS** is enabled on every table with user data. End-user requests carry the user's JWT; the
  only adapter allowed to use `service_role` is the documented user-administration one.

### 8.1 API surface

The API exposes 62 operations across twelve tags: `auth`, `configuration`, `documents`,
`health`, `inference`, `jobs`, `permissions`, `reanalysis`, `risks`, `roles`, `templates`, and
`users`. Every response uses one envelope (`success`, `message`, `data`, `errors`, `timestamp`),
the documented status codes, and pagination metadata for lists. The contract is snapshotted in
`backend/tests/contract/openapi.json`, and the frontend types are generated from it.

### 8.2 Data model

The public schema has 23 tables, including `organizations`, `profiles`, `organization_members`,
`roles`, `permissions`, `role_permissions`, `documents`, `chunks`, `document_analyses`,
`analysis_history`, `jobs`, `job_activities`, `model_configurations`, `extraction_templates`,
`risks`, `risk_history`, `risk_responses`, `pentest_followups`, `pentest_followup_risks`,
`pentest_responses`, `shared_documents`, `audit_log`, and `revoked_sessions`. The schema is
built by 40 SQL migrations applied with the Supabase CLI.

---

## 9. Privacy and security

- The original document and its text never reach a public third-party API. The only exception
  is the opt-in DeepSeek path for local testing, and it is never on by default.
- Logs, traces, and metrics never contain document text.
- Both buckets, `documents` and `responses`, are private. Downloads use short-lived signed
  URLs, and only for a caller with the permission.
- Deleting a document also deletes its file. A soft delete that leaves the object behind would
  leave a live PDF the interface no longer shows.
- Secrets come from environment variables, and the API refuses to start when a required one is
  missing.

---

## 10. Running it locally

### 10.1 Requirements

Python 3.14.10, `uv`, Node.js 24 or 26, npm 11, Supabase CLI 3.4.0, and Docker. The local
browser engine needs WebGPU. Exact pins and their verification dates are in
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md#1-stack-and-versions).

### 10.2 The three configuration files

| File | Purpose | Committed |
|---|---|---|
| `.env` (root) | Docker Compose variables | No |
| `backend/.env` | API: Supabase URL and keys | No |
| `frontend/.env` | Browser: URL and publishable key | No |

Each has a committed `.env.example` template. **All three must point at the same stack.** When
the backend runs in Docker, its connection URL (`host.docker.internal`) differs from the URL
the browser uses, so `SUPABASE_JWT_ISSUER` has to be set to the public issuer; otherwise every
valid token is rejected.

### 10.3 Commands

```bash
# Database: local Supabase stack and schema
supabase start
supabase db reset            # applies the 40 migrations and the seed

# Backend
cd backend
uv sync
uv run python -m uvicorn app.main:app --reload     # http://localhost:8000

# Frontend
cd frontend
npm install --legacy-peer-deps
npm run dev                                      # http://localhost:5173

# Or everything in containers
docker compose up -d --build api
docker compose --profile dev up -d --build --renew-anon-volumes frontend-dev
```

### 10.4 Seed data

```bash
cd backend
uv run python -m scripts.seed_users --password "<your-password>"
uv run python -m scripts.seed_synthetic_portfolio --email administrator@example.test
```

`seed_users` creates the test accounts, `seed_synthetic_portfolio` creates a document with a
synthetic vulnerability analysis, and `bootstrap_admin` creates the first administrator of a
fresh project. `supabase db reset` recreates the database, so run the seeders again after it.

---

## 11. Verification

```bash
# Backend (from backend/)
uv run pytest                     # unit, integration, and contract
uv run pytest -m unit             # unit only, no database
uv run ruff check . && uv run ruff format --check .
uv run mypy app
uv run lint-imports               # the four hexagonal contracts

# Frontend (from frontend/)
npm run typecheck
npm run test
npm run lint
npm run verify:design
npm run build                     # typecheck + design verification + production build
```

The integration tests run against a real local Supabase and need the four Supabase variables in
the environment. `SUPABASE_JWT_SECRET` is **not** in any `.env` file: take it from
`supabase status -o env` when running them. Unit tests must run **without** the `.env` file,
because the suite deliberately isolates itself from the developer's machine.

---

## 12. Repository layout

```text
backend/app/      domain, application, adapters, and worker
backend/tests/    unit, integration, and contract tests
backend/scripts/  seeders and the bootstrap script
frontend/src/     Vue application: api, stores, views, components, services, workers
frontend/scripts/ design verification
supabase/         configuration, SQL migrations, and seed data
shared/           fixtures shared by Python and TypeScript (chunking golden cases)
docs/             product, architecture, user stories, and operating guides
docs/synthetic/   the approved synthetic PDF used by the demo seeder
```

---

## 13. How work is organized

- **User stories guide the work.** They are the unit of delivery: each one describes user
  behavior, error paths, and acceptance criteria that become tests.
- **The checklist verifies.** A gate is not a task; it is a condition the code either satisfies
  or does not, and a checked item carries its evidence.
- **Decisions are recorded.** Anything that changes the folder structure, the data model, or
  the API contract becomes an ADR, and closing an open question updates both
  `docs/PENDING-DECISIONS.md` and the ADR in the same commit.
- **Nothing is invented.** An undefined requirement is marked `[OPEN]` or `[PENDING]` instead
  of being filled with a plausible example.
- **Commits** follow Conventional Commits in English, one objective per commit, on a branch
  that names the user story it closes.

---

## 14. Where to read more

| Topic | Document |
|---|---|
| What the product is and its constraints | [`docs/PRODUCT-CONTEXT.md`](docs/PRODUCT-CONTEXT.md) |
| Stack, architecture, data model, and ADRs | [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) |
| Open and pending decisions | [`docs/PENDING-DECISIONS.md`](docs/PENDING-DECISIONS.md) |
| User stories and their dependency graph | [`docs/HU/INDEX.md`](docs/HU/INDEX.md) |
| Shape of the analysis result | [`docs/ANALYSIS-RESULT-CONTRACT.md`](docs/ANALYSIS-RESULT-CONTRACT.md) |
| Frontend design system and screen map | [`docs/FRONTEND-ARCHITECTURE.md`](docs/FRONTEND-ARCHITECTURE.md) |
| Local setup in detail | [`docs/STARTUP.md`](docs/STARTUP.md) |
| Code contracts | [`SKILL.md`](SKILL.md) |
| Verification gates | [`CHECKLIST.md`](CHECKLIST.md) |
| Contribution rules | [`CONTRIBUTING.md`](CONTRIBUTING.md) |
| Working rules for agents | [`AGENTS.md`](AGENTS.md) |

---

## 15. External references

- [FastAPI](https://fastapi.tiangolo.com/)
- [Vue](https://vuejs.org/)
- [Supabase Storage](https://supabase.com/docs/guides/storage)
- [WebLLM](https://github.com/mlc-ai/web-llm)
- [Vercel Functions](https://vercel.com/docs/functions)
- [PostgREST](https://postgrest.org/)
