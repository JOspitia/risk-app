# Technical Architecture — Risk-app

> Stack, architectural style, folder structure, data model, deployment, and pipeline flow.
> This document is the technical source of truth. The product's **why** is in
> [PRODUCT-CONTEXT.md](PRODUCT-CONTEXT.md). The **code contracts** (how code is written) are in
> [../SKILL.md](../SKILL.md).

- **Status:** current
- **Last updated:** 2026-12-03

---

## 1. Stack and Versions

`[DECIDED]` Current, stable combination designed to work together. **Versions are pinned
exactly** in `pyproject.toml` and `package.json`: a stack that moves on its own is a stack
that breaks silently, and the breakage appears in production, not in the
`pyproject.toml`.

### 1.0 Pinned Versions

Verified against the official registries (PyPI, npm, and nodejs.org) on **2026-11-27**.

| Component | Version | Published | Note |
|---|---|---|---|
| Python | **3.14.10** | 2026-10-07 | **Not 3.15.** Vercel Functions does not offer 3.15 yet (see 1.0.1) |
| FastAPI | **0.165.0** | 2026-11-18 | `requires_python >= 3.11`; declares `Python :: 3.15` |
| supabase (Python SDK) | **2.34.1** | 2026-11-06 | `requires_python >= 3.11` (dropped 3.9 and 3.10 in 2.34.0) |
| botocore | **1.44.13** | 2026-11-27 | Retained for a future alternative S3 adapter; not used by the active upload flow |
| Vue | **3.5.46** | 2026-11 | 3.5 branch, active patch |
| Vite | **8.4.0** | 2026-11-26 | **Rolldown** bundler (`rolldown ~1.3.2`) |
| TypeScript | **6.0.3** | 2026-10 | **No 7.x.** TypeScript 7 does not expose a stable programmatic API and breaks `vue-tsc` (see 1.0.2) |
| vue-tsc | **3.3.14** | 2026-10 | Type-checking for `.vue` files. Requires TypeScript 6 |
| Node.js | **24 or 26** (LTS) | - | The actual minimum is set by `@supabase/supabase-js`: `>= 22.0.0` |
| @supabase/supabase-js | **2.119.2** | 2026-11-19 | `engines.node >= 22.0.0` |
| @mlc-ai/web-llm | **0.2.89** | 2026-11-17 | 175 models in the catalog. See 6.2 |
| chart.js | **4.6.3** | 2026-12-07 | The only chart library of the product (ADR-89) |
| vue-chartjs | **5.3.7** | 2026-12-07 | The Vue binding of `chart.js` (ADR-89) |
| Supabase CLI | **3.4.0** | 2026-11-24 | v3 branch (`latest`). The `v2.stable` dist-tag points to 2.122.1 |
| PostgreSQL | **17** | - | Supabase maintains branches 15 and 17; support for 14 ended on 2026-07-01 |
| PostgREST | **14** | - | The Supabase Data API |
| Supabase (plan) | **Free** | - | First deployment, ADR-21. Upgrade to Pro if the demo is paid work |

### 1.0.1 Why Python 3.14 Instead of 3.15

`[DECIDED]` **Python 3.14.10.** Vercel Functions offers **3.12 (default), 3.13, and 3.14**.
Version 3.15 is not yet available in the Vercel runtime: pinning 3.15.2 in
`pyproject.toml` would be a promise the deployment cannot keep, and the error would appear
on the first `vercel deploy`, not during review.

Python 3.15 is not *prohibited*: it is the newest version, and FastAPI already declares it
supported. It simply **cannot be deployed there yet**. If the customer contracts for a
private deployment (Docker, ADR-21), it can be upgraded to 3.15 there. The repository pin
follows the actual deployment environment, not whichever version happens to be newest.

### 1.0.2 Why TypeScript 6 Instead of 7

`[DECIDED]` **TypeScript 6.0.3 with `vue-tsc` 3.3.14.** TypeScript 7 is the native Go port
and is already `latest` on npm, but **it does not expose the JavaScript programmatic API**
required by ecosystem tools:

- `vue-tsc` needs it to type-check `.vue` files from the command line.
- `typescript-eslint` declares `>=4.8.4 <6.1.0` and **rejects** 7.0.
- Vue Language Tools has the same dependency.

The project uses Vue 3.5 single-file components, so `vue-tsc` is not optional: without it,
`.vue` files are not type-checked.

The combination Microsoft publishes for this case is to install both lines with aliases:

```jsonc
{
  "devDependencies": {
    "typescript": "npm:@typescript/typescript6@^6.0.2",   // JS API: vue-tsc, eslint, tests
    "@typescript/native": "npm:typescript@^7.0.2"          // native compiler: build and watch
  }
}
```

In v1, **only TypeScript 6** is used: one more dependency, a slower `tsc`, and nothing
gained. Version 7 can be added when the project has enough build volume to justify it or
when `vue-tsc` supports it stably.

**The Python SDK is pinned to 2.34.1, not the latest in the 2.x series.** Version 2.34.1
declares `requires_python >= 3.11` and therefore supports 3.14 without issue.

**The CLI has two active branches.** `latest` is v3 (3.4.0), and v2 remains active under
the `v2.stable` dist-tag (2.122.1). **v3** is used; v2 is noted in case a migration
workflow tool still requires it.

**Not `requirements.txt`: `pyproject.toml`.** The backend is managed with `uv`. The key
point is to keep backend dependencies **lightweight**: inference does not run in Python,
so there is no `torch` or `numpy` with heavy wheels. Only `fastapi`, `pydantic`, `httpx`,
and the Supabase SDK are needed.

`[DECIDED]` The frontend is **Vue 3.5.46**, not React. The original version of the context
document described React; this is explicitly corrected here so the old document is not
mistaken for current guidance.

### 1.1 Browser Requirements

`[DECIDED]` Browser mode (ADR-06) requires **WebGPU**. The minimum supported browsers are
listed in `PRODUCT-CONTEXT.md`, section 5.2: Chrome and Edge 113+, Firefox 141+ on Windows, and
**Safari 26 on macOS Tahoe 26 / iOS 26** — not macOS 15 or earlier.

### 1.2 Backend Toolchain

| Category | Choice | Note |
|---|---|---|
| Dependency manager | `uv` | Recommended by FastAPI; alternative: `pip` + venv |
| Validation and config | `pydantic` v2 + `pydantic-settings` | `pydantic-settings` reads `.env` |
| Data access | **Supabase HTTP client (PostgREST)** | See ADR-04. No `asyncpg` on the hot path |
| Migrations | **Supabase CLI** (`supabase/migrations/*.sql`) | Single source of truth. See ADR-32 |
| PDF ETL (v2, server) | `pymupdf` (fitz), `docling` for OCR | Depending on OCR needs (DP-03) |
| Browser LLM | `@mlc-ai/web-llm` + `pdf.js` | Primary v1 path |
| Server LLM (v2) | `ollama` (HTTP client) or `vllm` | Server mode only |
| Task queue | **Deferred to v2** | v1 does not enqueue: analysis runs on the client |
| Tests | `pytest`, `pytest-asyncio`, `httpx` | Integration tests against real Supabase |
| Quality | `ruff` (lint + format), `mypy` (strict typing), `import-linter` | The latter verifies the hexagonal boundary without waiting for a human |
| Client types | `openapi-typescript` + `openapi-fetch` | Frontend types are generated from OpenAPI, not written by hand |
| Containers | `docker compose` | Reproducible local environment + v2 worker |

**The backend dependency set is deliberately lightweight.** Inference runs in the browser,
so Python does not carry the weight of AI: there is no `torch`, `numpy` with heavy wheels,
or model server. The core is `fastapi[standard]`, `pydantic`,
`httpx` and the Supabase SDK, plus `pytest` for testing. **There is no Alembic**: migrations
are SQL applied by the Supabase CLI (ADR-32). A dependency whose value does not justify its
weight is rejected during review.

**The hexagonal boundary is verified automatically.** `import-linter` runs in continuous
integration from the first commit, with explicit contracts:

```toml
# backend/pyproject.toml
[tool.importlinter]
root_package = "app"

[[tool.importlinter.contracts]]
name = "The domain has no dependencies"
type = "forbidden"
source_modules = ["app.domain"]
forbidden_modules = ["app.application", "app.adapters", "app.worker", "fastapi", "pydantic", "httpx", "supabase"]

[[tool.importlinter.contracts]]
name = "The application does not know about adapters"
type = "forbidden"
source_modules = ["app.application"]
forbidden_modules = ["app.adapters", "fastapi"]
```

A forbidden dependency breaks continuous integration before it breaks review reproduction.

**Frontend types are generated, not written by hand.** The backend exposes its OpenAPI, and
the frontend consumes it:

```
npm run api:types    # reads backend/tests/contract/openapi.json and generates frontend/src/api/types.ts
```

The generated file is versioned so a contract change appears in the diff instead of only
surfacing at build time.

### 1.3 Frontend Toolchain

| Category | Choice | Note |
|---|---|---|
| Framework | Vue 3.5.46 (`<script setup>`, Composition API) | |
| Charts | Chart.js 4.6.3 + vue-chartjs 5.3.7 | Only in the metrics workspace (ADR-89) |
| Build | Vite 8.4.0 + TypeScript 6.0.3 | Rolldown bundler. `vue-tsc` 3.3.14 for `.vue` files |
| State | Pinia | Session state, engine configuration, documents |
| Routing | Vue Router | |
| Styles | Tailwind CSS 4 | Consistent with the original document version. The design system is in [`FRONTEND-ARCHITECTURE.md`](FRONTEND-ARCHITECTURE.md) (ADR-38) |
| HTTP client | Typed `fetch` with token interceptor | Native `fetch` is sufficient for the expected volume |
| Data client | `@supabase/supabase-js` 2.119.2 | Requires Node >= 22. Communicates with PostgREST |
| Browser ETL | `pdf.js` | Text extraction per page. **Bundled locally**, not from a CDN: offline mode requires it |
| Browser LLM | `@mlc-ai/web-llm` 0.2.89 | Runs in a Web Worker, **never** on the main thread |
| Chunking | Custom function shared with the backend | Same algorithm on both sides |
| Tests | `vitest` + `@vue/test-utils` | With test adapters for `WebGPU`, `WebWorker`, and `Cache API` |

**The LLM engine runs in a Web Worker.** Loading 1.5 to 3 GB of weights and then generating
tokens on the main thread would block the interface: the app would stop responding during
analysis, directly violating the requirement that the application remain responsive. Vite 8
bundles WebAssembly modules natively, so the worker can be imported directly.

**Page ranges are tested with shared golden cases (ADR-97).** Python and
TypeScript implement the same inclusive, one-based page-range contract for
valid integer inputs. `shared/chunking-cases.json` defines the expected ranges
for both pytest and Vitest. Update the fixture when valid range behavior changes.
The fixture does not require identical validation errors or cover browser text
processing.

---

## 2. Architectural Style

### 2.1 The Decision

`[DECIDED]` **Hexagonal (ports and adapters).** The domain core does not depend on FastAPI,
the database, or the LLM engine. FastAPI is the inbound adapter; Supabase, the LLM engine,
and storage are outbound adapters.

**Reasons for this architectural choice:**

1. There are **three interchangeable outbound adapters**: Supabase, the LLM engine (browser
   or server), and storage. The port at the center makes it possible to change engines
   without touching business logic.
2. The pipeline has **two execution modes** (browser and server). In a layered architecture,
   this case is handled with `if` flags scattered across services; with ports, it is handled
   by adding another adapter.
3. The **domain is tested without a database or network**, making it inexpensive to build
   chunking, Map-Reduce, and schema validation.
4. It is the **most expensive decision to reverse**, so it is made before writing code.

### 2.2 The Invariant

```
Request HTTP
    |
    v
[Inbound adapter]       <- FastAPI router: validates, orchestrates, chooses status
    |
    v
[Use case]              <- business logic, transaction, authorization
    |
    v
[Ports]                 <- interfaces defined by the domain
    |
    v
[Outbound adapters]     <- Supabase, LLM, storage
    |
    v
[Domain entity]
```

**Dependencies point inward, in one direction only.**

- The router may call the use case. It **cannot** call the repository.
- The use case may call ports. It **cannot** know about HTTP, JSON, or SQL.
- The outbound adapter implements a port. It **makes no decisions**: it maps data, not policies.
- The domain knows no framework: not FastAPI, SQLAlchemy, or Pydantic.

> The most common violation is a router querying the repository to check ownership or
> existence. That is business logic dressed up as a controller. It belongs in the use case.

### 2.3 Relationship to the Previous Layered Skill Version

The original skill specified a layered REST API
(`Controller -> Service -> Repository -> Model`). Its contracts remain valid and are
preserved in a one-to-one mapping. The difference is not in the contracts, but in the
**vocabulary** and **where the interfaces live**.

| Layered skill contract | Hexagonal role | Location |
|---|---|---|
| Request (input DTO) | Adapter input schema | `adapters/http/schemas/` |
| Controller (FastAPI router) | **Inbound adapter** | `adapters/http/routers/` |
| Service (business logic) | **Use case** (application layer) | `application/use_cases/` |
| Repository (interface + impl) | **Outbound port** / **outbound adapter** | `domain/ports/` + `adapters/supabase/` |
| Model (entity) | Domain entity | `domain/entities/` |
| Resource (output DTO) | Output mapper / presentation DTO | `adapters/http/schemas/` |
| Response (HTTP envelope) | API envelope | `adapters/http/responses.py` |
| Exception (domain errors) | Domain errors + HTTP mapping | `domain/errors.py` + `adapters/http/error_handlers.py` |
| Auth filter | Middleware + guard | `adapters/http/middleware.py`, `deps.py` |
| Audit context | Cross-cutting audit context | `application/audit/` |
| Transactions | Unit of work (port) | `application/unit_of_work.py` |

**The invariant is identical in both styles.** What changes in hexagonal architecture is
that the domain defines the interface and the infrastructure implements it, not the other
way around.

### 2.4 What Not to Overdesign

`[DECIDED]` Hexagonal architecture does **not** mean making everything hexagonal.

- A use case that only reads and writes one table does not need a port with five methods.
  Declare only the minimum port it uses.
- Do not create ports for third-party libraries that will not change (a PDF reader is not
  a port; it is an internal detail of the ETL adapter).
- Ports that are justified: **persistence**, **LLM engine**, **file storage**, **task
  queue**, **clock**.

---

## 3. Folder Structure

`[DECIDED]` Simple monorepo: backend and frontend in the same repository.

```
Risk-app/
|-- backend/
|   |-- vercel.json               # rewrites: Vercel uses `backend/` as Root Directory (ADR-73)
|   |-- api/
|   |-- app/
|   |   |-- domain/
|   |   |-- application/
|   |   |-- adapters/
|   |   `-- worker/
|   |-- scripts/
|   |-- tests/
|   `-- pyproject.toml
|-- docs/
|   |-- HU/
|   `-- synthetic/
|-- frontend/
|   |-- src/
|   |   |-- components/
|   |   |-- router/
|   |   |-- services/
|   |   |-- stores/
|   |   |-- views/
|   |   `-- workers/
|   `-- package.json
|-- shared/
|-- supabase/
|   |-- migrations/
|   `-- seed.sql
`-- README.md
```

This is a high-level map of the current repository. The detailed frontend structure is in
[`FRONTEND-ARCHITECTURE.md`](FRONTEND-ARCHITECTURE.md); the backend package boundaries are
in section 2.

### 3.1 English-first implementation rule

**Whenever implementation or verification work encounters project-maintained content that
is not in English, translating it is a priority within that work—not a cleanup to defer.**
This applies to source code, identifiers, comments, tests, UI copy, API documentation, user
stories, and operational guides. Update dependent tests and documentation in the same work
unit, and avoid leaving mixed-language content in the area being changed.

For API, database, or persisted identifiers, expand the work to coordinate every producer,
consumer, schema, migration, generated contract, and test under ADR-74. Do not make a
one-sided rename or postpone an encountered translation without recording the concrete
blocker and follow-up. No path is excluded.

**Core dependency rule:** `domain/` imports nothing from `adapters/`, `application/`, or
frameworks (FastAPI, Pydantic, HTTP client). Use cases know the domain and ports. Adapters
know the ports and the framework. The check is automated with `import-linter` (the `domain`
contract cannot import `adapters`).

---

## 4. Domain Model

`[DECIDED]` Four core entities, plus supporting entities.

| Entity | Responsibility | Key fields |
|---|---|---|
| `Document` | Analyzed PDF and its status | `id`, `user_id`, `organization_id`, `file_name`, `sha256_hash`, `total_pages`, `processing_mode`, `status`, `error_message`, timestamps |
| `Chunk` | Analysis unit (Map phase) | `id`, `document_id`, `chunk_index`, `start_page`, `end_page`, `summary`, `structured_data` (JSONB) |
| `DocumentAnalysis` | Consolidated result (Reduce phase) | `id`, `document_id` (unique), `executive_summary`, `risks` (JSONB) |
| `ExtractionTemplate` | Dynamic schema of fields to extract | `id`, `organization_id`, `name`, `version`, `schema` (JSONB), `instruction`, `active` |
| `Job` | Tracking for an analysis in progress | `id`, `document_id`, `user_id`, `type`, `status`, `progress`, `current_step`, `started_at`, `finished_at`, `duration_ms`, `error_message` |
| `JobActivity` | Log of executed steps | `id`, `job_id`, `type`, `message`, `start_page`, `end_page`, `duration_ms` |

Supporting entities: `Profile` (user role and organization), `ModelConfiguration` (AI engine
configuration), `Organization` (team/department), `OrganizationMember` (team membership
and role), `Role`, `Permission`, and `RolePermission` (granular permission matrix).

**Domain invariants** (independent of the database):

- A `Document` with `status = completed` has exactly one `DocumentAnalysis`.
- A `Document` with `status = completed` has `total_pages >= 1` and at least one `Chunk`.
- The sum of the block pages covers the document without gaps beyond the configured overlap.
- `sha256_hash` identifies the content: uploading the same file twice does not duplicate the
  job (see DP-06).
- A `DocumentAnalysis` cannot exist without a valid `document_id`; the FK is `ON DELETE CASCADE`.
- A `Job` with `status = completed` has `progress = 100` and a non-null `finished_at`.
- `progress` is monotonic: it never decreases within a `Job`.
- A `Job` belongs to one `Document`, and a `Document` has at most one
  active `Job` at a time.

---

## 5. Data Model

`[DECIDED]` PostgreSQL on Supabase. **Migrations with the Supabase CLI** (plain SQL in
`supabase/migrations/`). The schema is never edited by hand: each change is a new migration.
See ADR-32.

### 5.1 Tables

```sql
-- Organizations (teams / departments). Data-sharing unit.
create table organizations (
  id          uuid primary key default gen_random_uuid(),
  name      text not null,
  created_at   timestamptz not null default now()
);

-- Roles and granular permissions. The matrix lives in data, not code: adding a permission
-- does not require a deployment. Defined before `profiles` because they are referenced.
create table roles (
  key       text primary key,   -- admin | analyst | auditor
  name      text not null,
  description text,
  -- True = the role is built into the system and cannot be deleted or renamed.
  is_system   boolean not null default false,
  created_at   timestamptz not null default now()
);

create table permissions (
  key       text primary key,   -- documents.view | documents.analyze | ...
  name      text not null,
  description text not null,
  created_at   timestamptz not null default now()
);

create table role_permissions (
  role     text not null references roles(key) on delete cascade,
  permission text not null references permissions(key) on delete cascade,
  primary key (role, permission)
);

-- User profile. Extends auth.users (Supabase Auth).
create table profiles (
  id                        uuid primary key references auth.users(id) on delete cascade,
  organization_id           uuid references organizations(id),
  role                       text not null default 'analyst' references roles(key),
  first_name                text not null,
  last_name                 text not null,
  second_last_name          text,
  display_name              text,
  -- User email. Copied from `auth.users` when the account is created, so the user list
  -- does not have to read `auth.users` with `service_role` on every request.
  -- `auth.users` remains the source of truth; this is a copy.
  email                    text not null,
  -- True while the credential is still the auto-generated one sent by email.
  -- Cleared on the first sign-in with a password change.
  must_change_password    boolean not null default false,
  -- False = the user is deactivated: they cannot sign in, and the permission resolver
  -- treats them as having no permissions without querying `auth.users` on every request.
  active                    boolean not null default true,
  created_at                 timestamptz not null default now(),
  deleted_at              timestamptz
);

-- Membership in an organization with a team-specific role.
create table organization_members (
  organization_id uuid not null references organizations(id) on delete cascade,
  user_id      uuid not null references auth.users(id) on delete cascade,
  role             text not null references roles(key),
  created_at       timestamptz not null default now(),
  primary key (organization_id, user_id)
);

-- Revoked sessions. Signing out invalidates the token immediately (ADR-31).
-- Stores only the session_id, never the token. Rows expire with the token.
create table revoked_sessions (
  session_id   text primary key,
  user_id   uuid references auth.users(id) on delete cascade,
  revoked_at  timestamptz not null default now(),
  expires_at    timestamptz not null
);

-- Extraction templates: dynamic fields without a database migration.
create table extraction_templates (
  id               uuid primary key default gen_random_uuid(),
  organization_id  uuid references organizations(id),
  name           text not null,
  version          int  not null default 1,
  schema          jsonb not null,   -- JSON Schema: properties and required keys.
  instruction      text not null,
  active           boolean not null default true,
  created_at        timestamptz not null default now(),
  deleted_at     timestamptz
);

-- AI engine configuration, per user or per organization.
create table model_configurations (
  id                    uuid primary key default gen_random_uuid(),
  user_id            uuid references auth.users(id) on delete cascade,
  organization_id       uuid references organizations(id),
  scope                text not null,          -- user | organization
  model                text not null,
  execution_mode        text not null,          -- browser_local | python_server
  chunk_size_pages  int  not null default 3,
  overlap_pages       int  not null default 1,
  context_window      int  not null default 4096,
  temperature           numeric(3,2) not null default 0.10,
  updated_at        timestamptz not null default now(),
  deleted_at          timestamptz,
  -- Exactly one scope per row.
  constraint model_configurations_scope_unique check (
    (scope = 'user'     and user_id is not null and organization_id is null) or
    (scope = 'organization' and organization_id is not null and user_id is null)
  )
);

-- Analyzed document.
create table documents (
  id                uuid primary key default gen_random_uuid(),
  user_id        uuid not null references auth.users(id) on delete cascade,
  organization_id   uuid references organizations(id),
  file_name    text not null,
  sha256_hash       text not null,
  -- Object path in private storage. Null until uploaded.
  file_path      text,
  size_bytes      bigint not null default 0,
  mime_type         text not null default 'application/pdf',
  total_pages     int,
  processing_mode text not null,   -- browser_local | python_server
  status            text not null default 'in_progress',  -- in_progress | completed | error
  error_message     text,
  -- Time when the file was archived in the private bucket. Null if it was never uploaded.
  archived_at      timestamptz,
  created_at         timestamptz not null default now(),
  updated_at    timestamptz not null default now(),
  deleted_at      timestamptz
);

-- Documents shared with another user in the same organization.
create table shared_documents (
  document_id   uuid not null references documents(id) on delete cascade,
  user_id     uuid not null references auth.users(id) on delete cascade,
  shared_by_user_id uuid references auth.users(id) on delete set null,
  created_at      timestamptz not null default now(),
  primary key (document_id, user_id)
);

-- Analyzed chunk (Map phase). Cascades with the document: it has no soft delete.
create table chunks (
  id                  uuid primary key default gen_random_uuid(),
  document_id        uuid not null references documents(id) on delete cascade,
  user_id          uuid not null references auth.users(id) on delete cascade,
  chunk_index              int  not null,
  start_page       int  not null,
  end_page          int  not null,
  summary             text,
  structured_data jsonb not null,
  created_at           timestamptz not null default now(),
  unique (document_id, chunk_index)
);

-- Consolidated analysis (Reduce phase). One current analysis per document.
create table document_analyses (
  id                uuid primary key default gen_random_uuid(),
  document_id      uuid not null unique references documents(id) on delete cascade,
  user_id        uuid not null references auth.users(id) on delete cascade,
  template_id      uuid references extraction_templates(id),
  template_version int,
  -- Model that produced this analysis. Compared with the reanalysis model to explain
  -- differences that do not come from the template (HU-10 EC-05).
  model            text,
  total_chunks     int,
  executive_summary text,
  risks           jsonb,
  summaries         jsonb not null default '[]'::jsonb,  -- one summary per chunk
  created_at         timestamptz not null default now()
);

-- Analysis history: when a document is reanalyzed with another template, the previous
-- analysis is moved here instead of being overwritten (ADR-25).
create table analysis_history (
  id                uuid primary key default gen_random_uuid(),
  document_id      uuid not null references documents(id) on delete cascade,
  user_id        uuid not null references auth.users(id) on delete cascade,
  template_id      uuid references extraction_templates(id),
  template_version int,
  model            text,          -- model used in that analysis
  executive_summary text,
  risks           jsonb,
  summaries         jsonb,
  -- ID of the current analysis that replaced this one.
  replaced_by   uuid references document_analyses(id),
  created_at         timestamptz not null default now()
);

-- Manageable findings. The contract key is stable per document;
-- management fields are preserved during reanalysis.
create table risks (
  id                    uuid primary key default gen_random_uuid(),
  document_id          uuid not null references documents(id) on delete cascade,
  analysis_id           uuid references document_analyses(id) on delete set null,
  key                 text not null,
  title                text not null,
  description           text,
  confidence             text,
  evidence             jsonb,
  data                 jsonb not null default '{}'::jsonb,
  detected_in_analysis boolean not null default true,
  status                text not null default 'open',
  assignee           text,
  target_date        date,
  decision              text,
  decision_at        date,
  notes                 text,
  created_at             timestamptz not null default now(),
  updated_at        timestamptz not null default now(),
  unique (document_id, key)
);

-- Append-only history: writes occur only through authorized RPCs.
create table risk_history (
  id              uuid primary key default gen_random_uuid(),
  risk_id       uuid not null references risks(id) on delete cascade,
  user_id      uuid references auth.users(id) on delete set null,
  user_name        text, -- immutable capture of the display name at the time of the event
  type            text not null,
  note            text,
  previous_status text,
  new_status    text,
  created_at       timestamptz not null default now()
);

-- Tracking for an analysis in progress.
create table jobs (
  id              uuid primary key default gen_random_uuid(),
  document_id    uuid not null references documents(id) on delete cascade,
  user_id      uuid not null references auth.users(id) on delete cascade,
  type            text not null default 'analysis',  -- analysis | reanalysis
  status          text not null default 'queued',
                  -- queued | in_progress | completed | error | canceled | interrupted
  progress        int  not null default 0 check (progress between 0 and 100),
  current_step     text,      -- 'extracting' | 'analyzing chunk 7 of 50' | 'reducing'
  mode            text not null,  -- browser_local | python_server
  started_at     timestamptz,
  finished_at   timestamptz,
  duration_ms     bigint,
  -- Last heartbeat received. `created_at` is insufficient: later reports do not update it.
  -- This allows abandoned jobs to be detected (ADR-24).
  last_heartbeat_at timestamptz,
  error_message   text,
  created_at       timestamptz not null default now(),
  deleted_at    timestamptz
);

-- Log of executed steps (visible in the UI).
create table job_activities (
  id            uuid primary key default gen_random_uuid(),
  job_id    uuid not null references jobs(id) on delete cascade,
  -- Idempotency key sent by the client. A network retry with the same
  -- `report_id` does not duplicate rows (HU-08 CE-06).
  report_id    text not null,
  type          text not null,   -- extraction | chunk | reduce | persistence
  message       text,
  start_page int,
  end_page    int,
  duration_ms   int,
  created_at     timestamptz not null default now(),
  unique (job_id, report_id)
);

-- Audit log. Who did what, when, and from where.
create table audit_log (
  id            uuid primary key default gen_random_uuid(),
  organization_id uuid references organizations(id),
  user_id    uuid references auth.users(id) on delete set null,
  actor         text not null,          -- the actor's email or identifier
  action        text not null,          -- user.created | document.deleted | ...
  entity       text not null,          -- user | document | template | ...
  entity_id    uuid,
  details      jsonb,
  ip            inet,
  user_agent    text,
  created_at     timestamptz not null default now()
);

-- Indexes
create index documents_organization_idx        on documents (organization_id, created_at desc);
create index documents_user_idx    on documents (user_id, created_at desc);
create index documents_status_idx on documents (status) where status = 'in_progress';
create index chunks_document_idx     on chunks (document_id, chunk_index);
create index chunks_risks_gin on chunks using gin (structured_data);
create index document_analyses_document_idx    on document_analyses (document_id);
create index analysis_history_document_idx   on analysis_history (document_id, created_at desc);
create index risks_document_status_idx on risks (document_id, status);
create index risks_status_target_date_idx on risks (status, target_date);
create index risk_history_risk_created_idx on risk_history (risk_id, created_at desc);
create index risks_data_gin on risks using gin (data jsonb_path_ops);
create index jobs_document_idx    on jobs (document_id);
-- Supports lazy expiration: find active jobs without a recent heartbeat.
create index jobs_heartbeat_idx on jobs (status, last_heartbeat_at);
create index jobs_user_idx on jobs (user_id, created_at desc);
create index jobs_active_idx on jobs (status) where status in ('queued','in_progress');
create index job_activities_job_idx   on job_activities (job_id, created_at);
create index audit_log_organization_idx         on audit_log (organization_id, created_at desc);
create index extraction_templates_organization_idx on extraction_templates (organization_id, active);
create index organization_members_user_idx on organization_members (user_id);
-- A document with the same content is not uploaded again while it remains active.
create unique index documents_hash_unique
  on documents (user_id, sha256_hash) where deleted_at is null;
```

> **Note on `chunk_size_pages`.** The default value changed from 10 to 3. See section
> 6.2: WebLLM models come with a 4K-token context window, which 10 pages of dense text
> exceed.

### HU-13 expanded: reports, follow-ups, and responses

Migrations 032–035 and 038 extend the schema above without replacing finding identity:

- Each PDF is a pentest report/version. The service, version, name, owner, and date fields,
  along with `pentest_origen_id`, live in `documents`; there is no duplicate pentests table.
  Cloning creates a new document and does not copy vulnerabilities or files.
- `risks.document_id` associates findings with the specific version. The trigger assigns
  the default owner only when a risk is inserted; reanalysis preserves human changes.
- `pentest_followups` stores each follow-up once, and
  `pentest_followup_risks` associates one or more vulnerabilities. The record is
  append-only. SMTP is attempted after the write is confirmed, and the status is updated
  separately: an email failure does not delete the follow-up.
- `risk_responses` retains metadata and uploader; the bytes live in the private
  `responses` bucket. Direct upload requires the `risks.manage` permission, and reading
  inherits the visibility of the related document.
- `pentest_responses` stores the same metadata for an attachment associated with the whole
  report; the Storage path uses its own `user/pentest/document/file.pdf` segment. Both
  levels allow multiple private PDFs and do not require a relationship to a follow-up.

The base email template is composed by the use case. Creation/management of custom templates
remains open in PP-27 and is not considered closed by this implementation. Current document
deletion still does not clean up objects in the `responses` bucket; that change remains
pending in Gate 13 to preserve ADR-57's complete deletion contract.

> **Timestamp column naming.** The schema currently uses `created_at`, `updated_at`, and
> `deleted_at` throughout. Previously, `created_at` and
> `updated_at` were mixed in the same schema, and that mix had reached the DTOs in
> `SKILL.md`. Since the schema does not yet exist in any database, it is unified now rather
> than later: changing a column name later is a migration, not a rename.

> **Which tables have soft deletion.** Those the user can list and refer to independently:
> `profiles`, `documents`, `extraction_templates`, `model_configurations`, and
> `jobs`. Child records (`chunks`, `document_analyses`, `analysis_history`,
> `job_activities`, `shared_documents`) are deleted in a cascade with their
> parent: a chunk without a document has no meaning, and retaining it adds no value.

### Personal saved risk views

`public.saved_risk_views` (migration 048, ADR-95) stores a UUID, the owner profile and
organization foreign keys, a name, two bounded search strings, and a nullable finding
status. The index `(user_id, organization_id, name, id)` supports the scoped, ordered
metadata list. RLS requires the owner, active organization, and `documents.view` for
reads and writes; administrators cannot read or modify another user's views. The Data
API grants update only on the name and criteria columns. No finding, document, or
analysis rows are stored or read by this relation.

### 5.2 RLS

`[DECIDED]` RLS is enabled on every table containing user data.

**Organization isolation is resolved through `organization_members`, not through
`profiles.organization_id`.** The reason is concrete: `profiles` has only one
`organization_id`, but a user can belong to multiple teams (PP-01). If the policy relied
on `profiles`, a user in a second organization would see everything belonging to the
first. And if it relied only on `profiles`, an `analyst` without `analyses.view_all` could
read other analysts' documents in their team through PostgREST using their own JWT: the
permission matrix would be bypassed through the back door.

```sql
-- Helper functions live in the `security` schema (ADR-35).
-- `set row_security = off` prevents recursion: the function owner reads raw data
-- without reevaluating the policy on the table being queried.
create or replace function security.active_organization()
returns uuid
language sql stable security definer
set search_path = public, security
set row_security = off
as $$
  select m.organization_id
  from organization_members m
  join profiles p on p.id = m.user_id
  where m.user_id = auth.uid()
    and p.active
    and p.deleted_at is null
  limit 1;
$$;

grant usage on schema security to authenticated;

alter table documents enable row level security;

-- Read access: owned, shared, and organization documents when authorized by permission.
create policy documents_read on documents
  for select to authenticated
  using (
    deleted_at is null
    and (
      user_id = auth.uid()
      or security.document_shared_with_user(documents.id)
      or (
        organization_id = security.active_organization()
        and security.user_has_permission('analyses.view_all')
      )
    )
  );
```

**Why the `security` schema rather than functions in `public`.** `[DECIDED]` This is the
part of this section that took the most effort to discover, so it is explained here.

A RLS policy that queries another table **triggers that table's policy**. If that policy
queries the first table again, Postgres detects the cycle and aborts. The specific case
that appeared during implementation:

```
documents_read  ->  shared_documents  ->  documents_read
```

The first version of the policies defined helper functions in `public`, and the
`profiles` policy called `active_user()`, which queried `profiles`. The symptom was
`stack depth limit exceeded`, and the real effect was worse than the error: **when a
policy fails with an error, the row is not filtered**. Isolation was disabled while the
database appeared to work: migrations applied, queries returned, and every user could
see other users' documents.

Moving the functions to the `security` schema **did not solve the problem**: a
`security definer` function still triggers the policies of the tables it queries, because
`authenticated` does not have `BYPASSRLS`. Changing only the schema changed the error to
`infinite recursion detected in policy for relation "documents"`.

The solution requires all three pieces together:

1. The functions live in the `security` schema, which does not have RLS.
2. They are `security definer` **with `set row_security = off`**: the function owner
   (the role that created the schema, with `BYPASSRLS`) reads the tables without applying
   the policies. There is no recursion because the policy is not involved.
3. `grant usage on schema security to authenticated`; without it, policies fail with
   `permission denied for schema security` and have the same effect as in the previous
   point: the row is not filtered.

There is a fourth rule, applied to all policies: **no policy directly queries a table
that has RLS**. When needed, the query goes through a function in `security`. This prevents
the cycle from forming.

**The second half of the story: who can call the functions.** `[DECIDED]` The `security`
schema not only prevents recursion: **it also puts the helper functions out of reach of
`anon`**. It is the same decision for two different reasons, and they should not be
confused.

`public` is the schema exposed by the Data API. The `anon` role handles requests **without
a token**. Any function in `public` on which `anon` has `EXECUTE` can be called over HTTP
without authentication. And because RPC functions are `security definer`, they run with
the owner's privileges (`postgres`, which has `BYPASSRLS`): **RLS does not protect them**,
because the function, not RLS, makes the decision.

Verified against the local stack on 2026-11-28, before the fix:

```sql
set role anon;
select revoke_session('fake-session', now() + interval '1 hour');
-- INSERT 0 1   <-- unauthenticated write
```

`revoke_session` checked nothing: any visitor without a token could revoke any user's
session if they knew its `session_id` (which travels in the JWT). This is an authentication
denial of service. The other three functions did validate document or job ownership, so
they failed, but by accident rather than by design: any new function in `public` starts
with the same problem.

That is why the five RPCs were moved to the `security` schema (ADR-36) and `EXECUTE` was
revoked from `anon`. This is accompanied by `FORCE ROW LEVEL SECURITY`, which makes RLS
apply **to the table owner too**: without it, any query by `postgres` would bypass RLS.
The two go together: `FORCE` closes the door, and `set row_security = off` is the key used
by privileged functions.

> **When revoking, be careful which role you revoke from.** `public` is the role from
> which everyone inherits: revoking `EXECUTE` from `public` also removes the permission
> from `authenticated`, leaving policies unable to call their own helper functions. Revoke
> from `anon` explicitly and grant the permission back to `authenticated`. Verified on
> 2026-11-28, when the first version of the migration did this and the policies lost
> permission to invoke
> `active_organization`.

### 5.2.1 RPC functions: in `public`, with a closed ACL

`[DECIDED]` The five business RPC functions (`save_analysis`,
`record_activity`, `update_job`, `my_permissions`, `revoke_session`) **live in
`public`**, and their ACL grants `EXECUTE` only to `authenticated` and `service_role`. This
does not reverse ADR-36: it continues that decision, based on how PostgREST works.

**Why `public`.** PostgREST resolves functions only in exposed schemas, and its default
schema list is `public`. A function in `security` **cannot be invoked over HTTP**:
the `rpc/<name>` path does not accept a schema, and variants (`rpc/security.my_permissions`,
`/rpc/my_permissions`) do not work either. Verified against the cloud project on
2026-11-28: migration 008 left all five RPCs in `security`, and the response was

```
POST /rest/v1/rpc/my_permissions
400 PGRST202: Searched for the function public.my_permissions ... no matches were found
```

There are two options that do not require code changes: configure `extra_search_path` or
`db_schemas` in each project's dashboard. Both are rejected because **they depend on
manual configuration that is not recorded in the repository**: `supabase db reset`, a new
project, or a clean deployment would lose it. This project deploys through versioned
migrations (ADR-32), so anything not in a migration is not deployed.

ADR-04 specifies HTTP data access (PostgREST/RPC). Returning the functions to
`public` makes that decision executable.

**Why keep them closed to `anon`.** `[DECIDED]` The function ACL must be:

```
{postgres=X/postgres,authenticated=X/postgres,service_role=X/postgres}
```

The left-hand `=X` is omitted; it represents the `public` role (any role). Also revoke
**from `anon` explicitly**, not only from `public`: a privilege granted directly to a role
survives a revoke from an inherited role. Verified on 2026-11-28 on the local stack: with a
revoke only from `public`, all five ACLs remained
`{postgres=X,anon=X,authenticated=X,service_role=X}`, and `set role anon` executed them
without error.

The actual protection for these functions is not the ACL: **all are `security definer`
with `set row_security = off` and check membership in their own bodies**
(`auth.uid()`, `security.user_has_permission(...)`). A function reached without a session
cannot do anything useful: its internal check fails and returns an error. The ACL reduces
noise; the function body is the gate.

**The Supabase linter warning.** `[DECIDED]` Linter 0029
(`authenticated_security_definer_function_executable`) flags the five `public` functions
that are `security definer` and executable by `authenticated`. **The warning is
intentional and accepted.** The linter's remediation says to move it outside the exposed
schema **only if authenticated users should not be able to call it**. Here they must be
able to call these functions because they are the pipeline's write path (ADR-04, ADR-25)
and the read path for user permissions. This is a structural warning, not a defect: any
business RPC exposed to authenticated users will trigger it.

**What is fully restricted.** `[DECIDED]` The `security` schema **remains** and contains
the nine policy helper functions (`active_organization`,
`is_user_active`, `user_has_permission`, `is_member_of`, `document_is_visible`,
`document_shared_with_user`, `document_belongs_to_user`, `document_belongs_to_organization`,
`job_belongs_to_user`). They do need a separate schema: their concern is RLS recursion (ADR-35),
not HTTP exposure. Revoke schema `USAGE` and function `EXECUTE` from `public` **and from
`anon` explicitly**, and grant them to `authenticated`.

Verified in the cloud on 2026-11-28 (`has_function_privilege`):

| Check | `anon` | `authenticated` |
|---|---|---|
| `public.my_permissions()` | `false` | `true` |
| `public.save_analysis(...)` | `false` | `true` |
| `public.revoke_session(...)` | `false` | `true` |
| `security.active_organization()` | `false` | `true` |
| `USAGE` on the `security` schema | `false` | `true` |

And the HTTP behavior, using the publishable key and the admin's JWT:

| Request | No token | With JWT |
|---|---|---|
| `POST /rest/v1/rpc/my_permissions` | `401` `42501 permission denied` | `200`, the 14 permissions for the `admin` role |
| `POST /rest/v1/rpc/revoke_session` | `401` `42501 permission denied` | `403` `42501` if the session belongs to another user |
| `GET /rest/v1/profiles` | `200`, 0 rows | `200`, 1 row |



**Two layers, and why they are different.** RLS filters **rows**: which documents exist
and are visible. Permissions filter **actions**: what can be done with them. Both are
checked. RLS cannot implement the permission matrix by itself, and the matrix cannot know
which rows exist in another organization.

The use case checks permission **before** querying (ADR-30), so RLS does not need to
return `403`: if permission is missing, the use case never queries; if row access is
missing, RLS returns zero rows, resulting in a `404`.

Rules:

- The backend **does not** use the `service_role` key for end-user requests: doing so
  disables RLS and makes isolation depend only on application code. See DP-05.
- Service keys are used only in the worker, and even there queries are explicitly scoped
  by `user_id` or `organization_id`.
- Every table containing user data has RLS enabled, **including** `audit_log`,
  `shared_documents`, and `revoked_sessions`.

### 5.3 Indexes

Indexes are created alongside the tables, in the same block in section 5.1. They are
listed there so the complete DDL can be read in one place.

The supporting indexes are shown with their table definitions in section 5.1. In particular,
the partial indexes on active documents and jobs support duplicate detection and lazy job
expiration; the GIN indexes support JSONB queries.

### 5.4 Parameterized queries

`[DECIDED]` Every SQL query is parameterized. User input is never concatenated into SQL,
not even to construct `IN (...)`: generate the placeholders (`?`, `?`, `?`) and pass the
values separately.

### 5.5 Roles, permissions, and user creation

`[DECIDED]` The system has a **roles and permissions system** whose stated goal is to
ensure that each user sees exactly the information they are entitled to, beyond merely
signing in.

**The matrix lives in data, not in code.** A permission is a row. Adding a new permission
(for example, `templates.edit`) is an `insert`, not a deployment.

**Granular permissions** (initial catalog, `[PROPOSED]`):

| Key | Meaning |
|---|---|
| `documents.view` | View documents and their results |
| `documents.analyze` | Start an analysis |
| `documents.delete` | Delete (soft delete) documents |
| `documents.share` | Share a document with its organization |
| `files.download` | Download the original file through a signed URL |
| `files.delete` | Delete the file from storage |
| `analyses.view_all` | View analyses by other users in the organization |
| `templates.view` / `templates.edit` | View and modify extraction templates |
| `model_configuration.view` / `model_configuration.edit` | View and modify engine configuration |
| `users.manage` | Create users and assign roles |
| `organization.manage` | Change team roles and memberships |
| `audit_log.view` | View the audit log |

**Initial role matrix** `[DECIDED]`, with the ambiguity resolved:

The general rule is **"users see what the permission authorizes."** There is no fixed rule
of "only one's own" or "the team sees everything": the `role_permissions` row decides. This
allows the same application to support organizations with different policies without code
changes.

| Permission | admin | analyst | auditor |
|---|:---:|:---:|:---:|
| `documents.view` | yes | yes (whole organization) | yes (read-only) |
| `documents.analyze` | yes | yes | no |
| `documents.delete` | yes | own | no |
| `documents.share` | yes | yes | no |
| `files.download` | yes | whole organization | yes (read-only) |
| `files.delete` | yes | own | no |
| `analyses.view_all` | yes | yes (whole organization) | yes (read-only) |
| `templates.view` | yes | yes | yes (read-only) |
| `templates.edit` | yes | no | no |
| `model_configuration.view` | yes | yes | yes (read-only) |
| `model_configuration.edit` | yes | yes (own) | no |
| `users.manage` | yes | no | no |
| `organization.manage` | yes | no | no |
| `audit_log.view` | yes | no | yes (read-only) |

`[DECIDED]` By request confirmed in a meeting, the `analyst` role receives
`analyses.view_all` and `files.download`: it can view and download the documents and results
of its organization. The listing opens in the organizational scope and keeps the
`My documents` filter. The organization remains isolated by RLS and membership; these
permissions do not enable access between organizations, nor grant write access over other
people's documents.

**Application rules:**

- Check the permission **in the use case**, not only in the router. A router that checks
  the permission and a use case that checks it again is redundant; a router that checks it
  while the use case does not is a security hole.
- **The response follows a fixed order** (ADR-30): permission first, then the row.
  - If the user **does not have the permission** required for the action: **403**.
  - If they do, but the row is not found (it does not exist, or belongs to another
    organization and was filtered by RLS): **404**.

  This way, the use case does not need `service_role` to distinguish "does not exist" from
  "you cannot view it": if the permission is missing, it returns 403 without querying; if
  the permission is present, the query with the user's JWT has already applied RLS, and a
  missing row returns 404.
- A **403** is honest when the user already knows the resource exists because it is in their
  own organization. A **404** avoids confirming that an identifier from another organization
  exists.
- Organization membership is resolved through `organization_members`, so a user can
  belong to multiple teams with a different role in each.
- RLS and permissions are complementary, not redundant, layers: **RLS filters rows** and
  **permissions filter actions**. A missing permission must be denied, not "allowed by
  default."

### 5.6 User creation

`[DECIDED]` User creation is in scope and is performed **from the application** by the
`admin` user.

**Data collected by the admin:** first name, last name, second last name, email, and an
**auto-generated password** sent to the user's email, followed by account confirmation.

**The first administrator is not created with SQL.** Inserting the first `admin` user with
an `insert` into `auth.users` is fragile: Supabase expects coordinated rows in `auth.users`
and `auth.identities`, using GoTrue's internal format, which changes between versions. The
project uses an **idempotent bootstrap script** that calls the Supabase Admin API
(`service_role`) after applying the migrations:

```
uv run python -m scripts.bootstrap_admin --email admin@example.com --organization "<name>"
```

The script is idempotent: if the email already exists, it updates the profile and does not
create a duplicate. It runs **once**, after `supabase db push` and before the application is
used. It is the only place in the project that uses `service_role` to create users from the
console, justified because no `admin` yet exists to do so through the interface.

**Flow.**

```
POST /api/v1/users { first_name, last_name, second_last_name, email }
  1. The use case requires the 'users.manage' permission.
  2. A cryptographically strong temporary password is generated.
  3. The user is created in Supabase with email_confirm = false.
  4. The profile is recorded: names, surnames, role, and organization.
  5. An email is sent with the temporary password and confirmation link.
  6. Profile.must_change_password = true is set.
  7. The operation is recorded in the audit log with the actor.
```

**Email requires its own port.** `[DECIDED]` Sending email is an outbound capability, like
the LLM or database: a port is defined and the infrastructure implements it.

```python
# domain/ports/notifier.py
class EmailNotifier(Protocol):
    """Outbound port. Send email; do not decide what to write."""

    async def enviar_credencial_temporal(
        self, email: str, temporary_password: str, confirmation_link: str
    ) -> None: ...
```

Implementations: a real provider (Resend, Amazon SES, or SMTP) and a **development** one
that only writes the email to the log. The development implementation allows the flow to
be tested without subscribing to an email service.

**The auto-generated password is a specific security risk.** `[PROPOSED]` It travels in
plain text by email and remains in the mailbox. Two mitigations, both in scope:

1. **A mandatory password change is enforced.** `profiles.must_change_password = true`,
   and the frontend requires a change at first sign-in. The temporary password then stops
   working permanently.
2. **The safer alternative is a one-time link** instead of a password: the user chooses
   their own password and no one else sees it. This is the flow Supabase provides through
   `generate_link`. It requires configuring SMTP in Supabase and changes the email text.

The specification requires an auto-generated password, so that is what is implemented, with
the alternative documented. If the link is chosen, the change affects **only the email
body**: neither the port nor the use cases change.

**Security constraint.** Creating a user in Supabase requires `service_role`, which the
backend must generally not use. The exception is **narrow and explicitly scoped**:

- `service_role` lives in an **administration adapter** (`adapters/supabase/admin.py`), the
  only module in the project authorized to use it.
- That adapter exposes **only** provisioning operations: create a user, assign a role and
  organization, deactivate, and reset a password.
- No end-user request router reaches that adapter. The only endpoint that calls it requires
  the `users.manage` permission, which only `admin` has.
- Every provisioning operation is recorded in the audit log with the actor.
- `service_role` is **never** used to read or write business data: for that, the user's JWT
  is forwarded and RLS is allowed to filter.

> Documenting the exception is mandatory. A rule that says "do not use service_role" without
> naming the exception creates two examples: one that evades the rule silently and one that
> needs the exception but does not document it.

**Creation through the Supabase dashboard.** The administration adapter is a capability,
not a requirement: the same use case can create the user through the Admin API or delegate
to whoever administers the Supabase dashboard. The use case interface does not change.

### 5.7 Document Storage

`[DECIDED]` **Documents are stored.** ADR-20, 2026-11-27.

**The problem, with numbers.** Vercel Functions has a **read-only** filesystem, with a `/tmp`
directory of up to 500 MB that is ephemeral, belongs to a single instance, and does not
survive the invocation. In addition, the request body is limited to 4.5 MB (20 MiB in beta).
A 100-page PDF typically weighs between 5 and 30 MB: **it fits neither in the request body
nor on disk**. This is not a matter of "not having a way": it is physically impossible on
Vercel, so an external storage service is required.

**Why Supabase Storage.**

| Criterion | Supabase Storage | Vercel Blob | Direct S3 / R2 |
|---|---|---|---|
| Already in the stack | **Yes** (it is layer 3) | No | No: separate account, keys, and bucket |
| Permission model | **The same RLS and JWT** | Proprietary, without RLS | Separate IAM policies |
| Browser access | Direct with `supabase.storage.from(...).upload()` and session JWT | Direct | Direct |
| Future replacement with customer S3/SFTP | Adapter change | Adapter change | Already S3 |
| Cost | Included in the Supabase plan | Separate token and volume | Separate account and billing |

The decisive argument is not cost: **Supabase Storage uses the same JWT and RLS policies as
the rest of the system**. The active upload flow uses the native SDK
`supabase.storage.from('documents').upload()` from the browser, authenticated with the current
JWT; it requires no S3 credentials and does not generate a temporary upload URL. Downloads
continue to use the Storage REST API and a 3600-second signed URL. The S3-compatible adapter
and its dependency are retained, but are outside the active flow for a future migration if
the customer provides that storage. ADR-44 preserves the history of the previous decision;
ADR-45 records the current change.

**Private bucket, with limits enforced by the bucket.**

```sql
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
  'documents', 'documents', false,
  52428800,                                  -- 50 MB (the Free plan limit)
  array['application/pdf']
);

-- Policies on storage.objects control every file operation,
-- including the creation of signed URLs.
-- The path is {organization_id}/{user_id}/{document_id}.pdf, so BOTH
-- first segments are checked: validating only the first would let a user write
-- inside another user's folder in the same organization.
-- The current text of each policy is in the migrations, which are the source of
-- truth: 004 (bucket and initial policies), 018 (read by permission),
-- 019 (native upload), and 020 (rewrite for retry). Summary:

-- 019: native browser upload. Requires permission, the user's own prefix, and a
-- registered document that has not yet been archived.
create policy files_insert on storage.objects
  for insert to authenticated
  with check (
    bucket_id = 'documents'
    and security.user_has_permission('documents.analyze')
    and (storage.foldername(name))[1] = security.active_organization()::text
    and (storage.foldername(name))[2] = auth.uid()::text
    and name ~ '^[0-9a-fA-F-]{36}/[0-9a-fA-F-]{36}/[0-9a-fA-F-]{36}\\.pdf$'
    and exists (
      select 1 from documents d
      where split_part(name, '/', 3) = d.id::text || '.pdf'
        and d.organization_id::text = (storage.foldername(name))[1]
        and d.user_id = auth.uid()
        and d.file_path is null
        and d.deleted_at is null
    )
  );

-- 018 and 020: read access. The `files.download` permission enables reading files in
-- the organization. Without it, only two things can be read: the user's own archived file,
-- and the user's own object for a document that is not yet archived, which needs
-- confirmation (which only requires `documents.analyze`).
create policy files_read on storage.objects
  for select to authenticated
  using (
    bucket_id = 'documents'
    and (
      (
        security.user_has_permission('files.download')
        and (
          (storage.foldername(name))[1] = security.active_organization()::text
          or exists (
            select 1 from documents d
            where d.file_path = name
              and d.user_id = auth.uid()
              and d.deleted_at is null
          )
        )
      )
      or exists (
        select 1 from documents d
        where split_part(name, '/', 3) = d.id::text || '.pdf'
          and d.organization_id::text = (storage.foldername(name))[1]
          and (storage.foldername(name))[2] = auth.uid()::text
          and d.user_id = auth.uid()
          and d.file_path is null
          and d.deleted_at is null
          and security.active_organization() is not null
      )
    )
  );

-- 020: rewrite the object of a document that has not yet been archived.
-- Without this, retrying an upload that had already left the object in Storage
-- hit a dead end (CA-10). `file_path IS NULL` is the condition: an archived
-- document is never rewritten.
create policy files_update on storage.objects
  for update to authenticated
  using (
    bucket_id = 'documents'
    and security.user_has_permission('documents.analyze')
    and (storage.foldername(name))[1] = security.active_organization()::text
    and (storage.foldername(name))[2] = auth.uid()::text
    and name ~ '^[0-9a-fA-F-]{36}/[0-9a-fA-F-]{36}/[0-9a-fA-F-]{36}\\.pdf$'
    and exists (
      select 1 from documents d
      where split_part(name, '/', 3) = d.id::text || '.pdf'
        and d.organization_id::text = (storage.foldername(name))[1]
        and d.user_id = auth.uid()
        and d.file_path is null
        and d.deleted_at is null
    )
  );

-- File deletion is authorized by the same rule as reading. Without this
-- policy, a user could not delete their own file, as required by RF-25.
create policy storage_objects_delete on storage.objects
  for delete to authenticated
  using (
    bucket_id = 'documents'
    and exists (
      select 1 from documents d
      where d.file_path = name
        and d.user_id = auth.uid()
        and d.deleted_at is null
    )
  );
```

**The object key is the path, and the path encodes the scope:**
`{organization_id}/{user_id}/{document_id}.pdf`. This lets an RLS policy resolve access by
prefix, without a lookup table, and the file inherits its document's isolation.

**The file does not pass through the backend.** `[DECIDED]` The upload goes **directly from
the browser to storage**. This is Vercel's own recommendation for files above the request
body limit, and avoids sending a 30 MB PDF through a 300-second function.

```
1. The browser calculates the PDF hash locally.
2. POST /api/v1/documents  { file_name, sha256_hash, total_pages }
   -> the backend validates metadata and creates the document (status 'in_progress')
   -> responds 201 with { document_id, path }
3. `supabase.storage.from('documents').upload(path, file)` uploads with the JWT
   from the user; RLS validates permission, ownership, and prior registration.
4. POST /api/v1/documents/{id}/file  -> the backend saves the path and confirms.
```

Step 2 also **validates the declared size and type before registration**. The browser
validates the magic bytes; the bucket again limits the size and permitted MIME types.

**Download through a short-lived signed URL.** `[DECIDED]` The bucket is private: there is no
public URL. The backend generates a signed URL valid for **1 hour** at most, only for users
with the `documents.view` permission, and records it in the audit log. A signed URL works for
anyone who has it until it expires: that is why its TTL is short and why it is generated by
the backend, which knows whether the permission exists.

**Analysis does not depend on the upload.** `[DECIDED]` These are two independent actions:
analysis runs in the browser using the local file, and upload is archiving. The pipeline
never waits for the upload, or vice versa. Therefore, the document can be analyzed even if
the upload fails, and vice versa.

**Retention.** `[PROPOSED]` In v1, documents are retained until the owner or an administrator
deletes them. There is no automatic expiration. The actual retention policy (how long and
under what legal basis) is an open question (DP-15), because the project is intended for a
real company, where retention is not an engineering decision.

---

## 6. ETL and LLM Pipeline

### 6.1 Stages

| Stage | Input | Output | Component | Where it runs in v1 |
|---|---|---|---|---|
| 0. Archiving | Local PDF | File in private storage | Browser -> Supabase Storage | Browser (direct upload) |
| 1. Intake | PDF file | Bytes in browser memory | File selection | Browser |
| 2. Extraction | PDF | Text per page | `pdf.js` in Web Worker | Browser |
| 3. Cleanup | Text per page | Normalized text | Shared pure function | Browser |
| 4. Chunking | Text | List of chunks with page ranges | Shared pure function | Browser |
| 5. Map | Chunk + template | Validated JSON + partial summary | WebLLM | Browser |
| 6. Reduce | Partial summaries | Executive summary | WebLLM | Browser |
| 7. Persistence | Document + chunks + analysis | Rows | Use case + persistence port | Server |
| 8. Reporting | In-progress job | Progress, current step, duration | Use case + jobs port | Server |

**The PDF never leaves the user's device.** The server receives only the extracted results,
which the backend validates against the template schema before persisting.

`[DECIDED]` **Exception: the file is archived.** Under ADR-20, the document is saved in
private storage so it can be retrieved later. Analysis remains local: the file is uploaded
for archival, not because the server needs it to do its work.

The privacy consequence is real and must be stated: **the document no longer stays on the
user's device**. The project's critical requirement changes from "the file never leaves" to
"the file is sent only to project-controlled storage, with RLS, short-lived signed URLs, and
deletion on request." See section 3 of `PRODUCT-CONTEXT.md`.

### 6.2 The Constraint That Defines Chunking

`[DECIDED]` **Chunk size is derived from the model's context window; it is not hard-coded.**

WebLLM prebuilt models come with a default context window of **4096 tokens**. A 10-page
chunk of dense text is around 4,000 to 6,000 tokens: it does not fit. With the original
10-page value, the model call is truncated or fails, and the failure appears as "the model
returns garbage" instead of "the chunk is too large."

Calculation formula:

```
tokens_per_page  ~= 600 to 900   (estimate; calibrate with real documents)
reserved_tokens  = instruction + JSON schema + expected output tokens
pages_per_chunk = floor((context_window - reserved_tokens) / tokens_per_page)
```

With a 4K window and 1,200 tokens reserved, ~2,900 usable tokens remain, which means
**3 or 4 pages per chunk**. Hence the default value of 3.

That value is the initial chunking. Before inference, Map subdivides again at full-page
boundaries using the call's effective budget: window minus maximum output, prompt, schema,
and safety margin.

**The value changes with the engine.** The value 3 is not hard-coded: it comes from the
active model's context window.

| Engine | Context window | Approx. pages per chunk | Hierarchical Reduce |
|---|---|---|---|
| Browser models (WebLLM) | 4,096 | 3 | Required: 100 pages produce ~50 summaries |
| Small server model | 8,192 | 8 | Required |
| Hosted provider with a large window | 200,000 | ~200 (the entire document) | Unnecessary: fits in one pass |

That is why the engine is configurable per user and organization: the same system serves
a team with modest hardware and one with an enterprise contract for a large-window model,
without changing code.

Consequences that follow from this approach:

- **Overlap also consumes context window.** `overlap_pages` is subtracted before dividing.
- **Reduce can overflow.** With 100 pages and chunks of 3, there are ~50 partial summaries.
  At 200 tokens each, that is ~10,000 tokens: it does not fit in 4K. Reduce must be
  **hierarchical**: summaries are grouped into batches that fit and each batch is reduced,
  then the intermediate results are reduced. Documents up to ~200 pages fit in two levels.
- **`context_window` is per model, not global.** Changing the model changes the chunking.
  The configuration console displays the derived value, not a free-form field.

### 6.3 Where the Pipeline Lives

`[DECIDED]` In v1, the pipeline runs **in the browser**. The frontend:

1. Detects device capability (`navigator.gpu`, memory, Cache API).
2. Requests explicit consent and downloads the model to Cache API / IndexedDB.
3. Extracts text with `pdf.js` in a Web Worker.
4. Splits into chunks using the shared function.
5. Runs Map and Reduce with WebLLM.
6. Sends the results to the API, which validates and persists them.

The backend **does not enqueue anything in v1**: it receives already-computed results. The
queue and ETL worker arrive in v2, when server mode exists.

### 6.4 Structured LLM Output

`[DECIDED]` LLM output **is validated against the template schema before persisting**. If
validation fails, it is retried with the validation error in the prompt (the number of
retries is bounded, 2 by default). Invalid JSON never reaches the database.

```
template.schema  ->  dynamic Pydantic model  ->  LLM call with JSON schema
    ->  parsing  ->  validation  ->  retry or domain error
```

WebLLM supports grammar-constrained generation (JSON Schema) through `response_format`. This
greatly reduces retries, but **does not replace them**: backend validation remains mandatory
because the client is not a trust boundary. Verify the exact signature in the pinned version
of `@mlc-ai/web-llm` (**0.2.89**, section 1.0).

### 6.5 Privacy at the Output Boundary

`[DECIDED]` **By default, the LLM engine port has only local implementations.** The rule
"no document is sent to a third party" is verified in the adapter, not the use case: the use
case does not know where the call goes.

In v1 this is literal: **the document does not reach the server**. The server never sees the
PDF, its text, or its images.

**The port is ready for a hosted provider, but enabling one is an explicit decision.**
`[DECIDED]` If the customer has a contract with a model provider (Anthropic, OpenAI, or
another), the corresponding port implementation can be added. But this **changes the
product's privacy posture**, so:

1. It requires its **own ADR** recording: which provider, what data leaves, which regions,
   which contract supports it, and who approved it.
2. **It is not the default.** The port starts with the local implementation; the hosted one
   is explicitly enabled.
3. **Modes are not mixed**: one request must not go to a hosted provider and another to a
   local one without the user's knowledge. The execution mode is selected and displayed.
4. The **outgoing text** is still document text. Therefore, the decision requires the
   customer's contract to explicitly cover it, not merely that a provider "is available."

> This is possible without rewriting because of the hexagonal decision: the LLM engine is a
> port, not an embedded call. When the customer brings a contract, another adapter is added.
> Use cases, the domain, and the interface do not change.

**Changing providers changes chunking, and the system accounts for it.** See section 6.2:
chunk size is derived from the model's context window. A model with a 4K window produces
3-page chunks; one with a 200K window produces much larger chunks, and hierarchical reduction
is no longer necessary. When the engine changes, the derived value changes automatically.
That is why `context_window` is a model property, not a free-form parameter.

### 6.6 Hosted Mode — Out of Scope for v1

`[DECIDED]` **DP-11 was resolved as browser-only.** The project **does not** host the model:
the user is administrative staff and will not install an LLM or provision a GPU. Accordingly,
v1 **does not need**:

- a model server (no GPU or dedicated RAM),
- a Python ETL worker,
- a server-side queue.

This brings operating costs close to zero and lets everything fit on Vercel + Supabase.

`[PROPOSED]` If a hosted mode is introduced (it is not currently planned), the change is:

- The frontend uploads the PDF to the upload endpoint, which responds with `202`.
- The worker (Docker) runs ETL with PyMuPDF and the LLM with Ollama or vLLM.
- The pipeline remains the same; only the ETL and LLM adapters change.
- The server queue (`pgmq`) is introduced, and the worker runs in a container.
- The `job` contract **does not change**: same progress, same activity log, same states.

The use case is the same. That is exactly the proof that the hexagonal decision was right.

### 6.7 Job Tracking: Progress, Duration, and Activities

`[DECIDED]` Analysis is a long-running operation. The user must be able to tell **how much
is left, how long it has taken, and what has happened**, without reloading the page or
blocking the application.

**One model for both modes.** Tracking does not live "in the browser" or "on the server": it
lives in the `jobs` table, and both modes write to it under the same contract. The UI
consumes one endpoint, and the data model does not change when the mode changes.

| Moment | Writer | What is written |
|---|---|---|
| Analysis is launched | API | `job` in `queued`, `progress = 0` |
| Processing starts | API or browser | `status = in_progress`, `started_at`, `current_step` |
| Progresses | API or browser | `progress` and `current_step` (monotonic) |
| Each step | API or browser | row in `job_activities` |
| Finishes | API | `status = completed \| error`, `finished_at`, `duration_ms` |

**Rules:**

- `progress` is an integer from 0 to 100 and **never decreases**, regardless of who writes it.
- `progress` is calculated by the fraction of known work, not elapsed time: with 34 chunks,
  each chunk is worth ~1.7 points. Time-based estimates lie when one chunk is slower than others.
- `current_step` is human-readable text: "analyzing chunk 7 of 34." It is not a machine state;
  it is the latest information the user wants to read.
- `duration_ms` is calculated on the server from `started_at` and `finished_at`. The
  client's clock is not reliable for this.
- The browser reports progress **to the reporting endpoint**, rather than writing directly
  to the database. The database does not accept progress from a client that does not own the job.

**The asynchronous queue lives on the client.** `[DECIDED]` Because the LLM runs in the
browser (ADR-06), **there is no server queue** in v1. The work runs on the user's device,
and asynchrony is provided by two things:

1. **The Web Worker**, which runs extraction and the LLM without blocking the interface. The
   app remains responsive while a document is analyzed: this directly satisfies the
   requirement that the application remain unaffected.
2. **A client-side queue**: if the user selects several documents, they are queued and
   processed one at a time, in order. Each has its own `Job`.

The server does not run the analysis, but **it is the authority on state**: it registers the
job, receives progress, and persists it. The client reports; the server decides.

```
Client (browser)                         Server
---------------------                     --------
User selects 5 PDFs
 -> creates 5 jobs  -------------------->  POST /jobs  (queued)
 -> Web Worker processes the first
    -> reports progress  --------------->  POST /jobs/{id}/progress
     -> on completion, sends results -->  POST /documents (atomic registration)
 -> next document...
```

**State lives on the server; execution lives on the client.** That is why the `job`
contract is the same one a worker would use: if a hosted mode is added in the future, the
worker consumes the same contract and the UI does not change.

**Abandoned job.** `[DECIDED]` If the user closes the tab in the middle of analysis, the job
remains in `in_progress` forever. This is addressed with two mechanisms:

- The client sends a **heartbeat** with each progress report. A job with no heartbeat for
  more than N minutes is considered abandoned.
- **Lazy expiration** marks jobs without a heartbeat as `interrupted` when someone views
  them (ADR-24). No process runs to search for them.

Without this, an abandoned analysis leaves the document in limbo, where the user sees it as
"in progress" forever.

**Why there is no `cron`.** On Vercel Hobby, Cron Jobs run **once a day**, and a more
frequent expression **fails deployment**. A task every 2 minutes cannot be configured on
the plan used for the first deployment (ADR-21). Lazy expiration solves the same problem
without depending on the plan: the job is cleaned up the first time someone views it, which
is exactly when it matters.

**Server queue: for the future, not for v1.** `[PROPOSED]` If a hosted mode is added, the
queue is introduced as `pgmq` inside Postgres: the message carries `job_id` and
`document_id`, and the worker consumes from there. It is documented because the job design
already accounts for it, but **v1 does not need it and must not build it**.

```
[POST /jobs]        ->  creates the job (queued) and returns { job_id }
[POST /jobs/{id}/progress]  ->  the client reports progress and activities
[POST /documents]      ->  records the atomic result (document + chunks + analysis)
                           and marks the job as completed
```

**UI updates.** `[DECIDED]` Polling the job endpoint is sufficient for this volume and does
not require keeping connections open, which is a real constraint on function platforms. If
needed later, the same endpoint can serve SSE.

### 6.8 The JSON Artifact and Output DTO

`[DECIDED]` **The analysis result is JSON containing summaries of all chunks and the
executive summary**, and that JSON is what is stored and queried.

```json
{
  "document_id": "...",
  "template": { "id": "...", "version": 1 },
  "total_chunks": 50,
  "summaries": [
    { "chunk_index": 0, "pages": "1-3", "summary": "...", "data": { } },
    { "chunk_index": 1, "pages": "4-6", "summary": "...", "data": { } }
  ],
  "executive_summary": "...",
  "risks": [
    {
      "key": "r-3f9a2c",
      "title": "Handling credentials without encryption",
      "description": "Credentials appear in plaintext in section 4.2.",
      "data": { "category": "Security", "severity": "High" },
      "evidence": { "pages": [12, 13], "quote": "The system stores keys in plaintext." },
      "confidence": null
    }
  ]
}
```

**The result contract.** Each `risks` element has a **fixed** shape, with a wrapper of
ours and content defined by the customer:

- **Wrapper (ours):** `key`, `title`, `description`, `evidence`, `confidence`.
- **Content (from the template):** `data`, which contains the risk fields defined by the
  customer (`severity`, `category`, `cvss`...).

The complete contract, including the rationale for each field, is in
[`ANALYSIS-RESULT-CONTRACT.md`](ANALYSIS-RESULT-CONTRACT.md).

**Why it matters now, before the management phase exists.** `key` is stable within an
analysis, which allows two analyses of the same document to be compared and history to be
added later. And `evidence` requires each risk to point to the page where it appears: a risk
without a page cannot be verified by the user, which is exactly why they uploaded the PDF.

**How it is stored.** `document_analyses.summaries` (JSONB) stores the complete array;
`executive_summary` and `risks` are separate because they are queried and filtered
differently. Chunks are also stored in their own table, which is the source for details.

**How it is delivered.** The JSON is **not** returned raw by the API. An output DTO maps it:

```python
# adapters/http/schemas/analysis.py
class ChunkSummaryResource(BaseModel):
    chunk_index: int
    pages: str
    summary: str

class EvidenceResource(BaseModel):
    """Where the risk is in the document. Without this, it cannot be verified."""
    pages: list[int]
    quote: str | None = None

class AnalysisRiskResource(BaseModel):
    """An analysis risk. The wrapper is fixed; `data` is defined by the template."""
    key: str
    title: str
    description: str
    data: dict
    evidence: EvidenceResource
    confidence: str | None

class AnalysisResource(BaseModel):
    """What the client sees of the analysis. The security boundary."""
    document_id: UUID
    total_chunks: int
    executive_summary: str | None
    risks: list[AnalysisRiskResource]
    summaries: list[BlockSummaryResource]
    template_version: int | None
    template_name: str | None
    analyzed_at: datetime | None

    @classmethod
    def from_model(cls, analysis: DocumentAnalysis) -> "AnalysisResource":
        # user_id, sha256_hash, internal columns: NOT exposed
        ...
```

Rules:

- The DTO decides what is exposed. Adding a field to the entity does **not** add it to the DTO.
- The DTO contains **no** business logic or data access.
- The database `JSONB` is a persistence detail. The DTO is the public contract: if the JSON
  shape changes, the DTO absorbs the change and the frontend is unaffected.

**In the future.** When the system stores records to answer questions (RAG), this JSON is the
entry point: the per-chunk summaries are the fragments that are indexed. `document_id` and
the chunk `chunk_index` are the keys that make it possible to reconstruct the source of each
answer. That is why the JSON is stored with the template and page references.

---

## 7. API HTTP

`[DECIDED]` REST. Prefix `/api/v1`. The response envelope and status codes follow
[SKILL.md](../SKILL.md).

| Method | Route | Description | Auth |
|---|---|---|---|
| GET | `/health` | Process health check | No |
| GET | `/ready` | Readiness check: database and schema | No |
| POST | `/api/v1/auth/logout` | Ends the session and immediately revokes the `session_id` | Yes |
| POST | `/api/v1/auth/change-password` | Confirms the temporary credential change and clears the flag | Yes |
| GET | `/api/v1/auth/me` | User, role, organization, and effective permissions | Yes |
| GET | `/api/v1/configuration/model` | Effective engine configuration | Yes |
| PUT | `/api/v1/configuration/model` | Saves configuration (user or organization) | Yes |
| DELETE | `/api/v1/configuration/model` | Deletes personal configuration and restores the organization configuration | Yes |
| GET | `/api/v1/templates` | Lists visible templates, their versions, and whether they are active | Yes, `templates.view` |
| GET | `/api/v1/templates/filter-options` | Visible template versions and analysis counts, for filtering documents | Yes, `templates.view` |
| POST | `/api/v1/templates` | Creates a template (admin) | Yes, `templates.edit` |
| GET | `/api/v1/templates/{id}` | Template details and versions | Yes, `templates.view` |
| PUT | `/api/v1/templates/{id}` | Edits the template by creating a new version | Yes, `templates.edit` |
| PUT | `/api/v1/templates/{id}/versions/{version}/activate` | Activates a specific version | Yes, `templates.edit` |
| PUT | `/api/v1/templates/{id}/versions/{version}/deactivate` | Deactivates a specific version | Yes, `templates.edit` |
| GET | `/api/v1/documents` | Paginated list filtered by status and scope | Yes |
| POST | `/api/v1/documents` | Registers the document and returns a signed upload URL | Yes, `documents.analyze` |
| POST | `/api/v1/documents/upload` | Uploads the PDF for server-side analysis (v2) | Yes |
| GET | `/api/v1/documents/{id}` | Details, status, and analysis | Yes |
| GET | `/api/v1/documents/{id}/chunks` | Chunks with their structured data | Yes |
| GET | `/api/v1/documents/{id}/history` | Previous analyses of the document (after reanalysis) | Yes |
| DELETE | `/api/v1/documents/{id}` | Soft-deletes the document and deletes the archived file | Yes, owner or admin |
| GET | `/api/v1/documents/{id}/analysis` | Complete analysis (output DTO) | Yes |
| POST | `/api/v1/documents/{id}/analysis` | Registers and persists the analysis result | Yes (owner) |
| POST | `/api/v1/documents/{id}/file` | Confirms the upload and saves the path | Yes, owner |
| GET | `/api/v1/documents/{id}/download` | Signed download URL (1 hour) | Yes, `documents.view` |
| POST | `/api/v1/documents/{id}/reanalysis` | Reanalyzes an archived document with the current template | Yes, `documents.analyze` |
| GET | `/api/v1/documents/{id}/reanalysis` | Reanalysis status: eligibility, template, and reason if unavailable | Yes, `documents.analyze` |
| GET | `/api/v1/documents/{id}/comparison` | Comparison of the current and previous analysis, by `key` | Yes, `documents.analyze` |
| GET | `/api/v1/jobs/{id}` | Progress, current step, duration, and activities | Yes |
| POST | `/api/v1/jobs` | Opens a job for a document (reported by the client) | Yes |
| POST | `/api/v1/jobs/{id}/progress` | Client reports progress and activities | Yes (owner) |
| POST | `/api/v1/jobs/{id}/cancel` | Cancels an active job and releases the document | Yes (owner) |
| GET | `/api/v1/jobs` | User's job list | Yes |
| GET | `/api/v1/users` | Organization user list | Yes, admin |
| POST | `/api/v1/users` | Creates a user, assigns a role, and sends the temporary credential | Yes, admin |
| PATCH | `/api/v1/users/{user_id}` | Changes role, organization, or status | Yes, admin |
| POST | `/api/v1/users/{user_id}/credentials` | Generates a new temporary credential and resends it by email | Yes, admin |
| GET | `/api/v1/roles` | Role catalog and permissions | Yes, `organization.manage` |
| GET | `/api/v1/audit-log` | Paginated organization audit log | Yes, `audit_log.view` |
| GET | `/api/v1/risks/saved-views` | Paginated personal filter criteria in the current organization | Yes, `documents.view` |
| POST | `/api/v1/risks/saved-views` | Creates a named personal view | Yes, `documents.view` |
| PUT | `/api/v1/risks/saved-views/{view_id}` | Replaces the name and criteria on one existing personal view | Yes, `documents.view` |

See [HU-13](HU/HU-13-RISK-MANAGEMENT.md#personal-saved-risk-views-api-adr-95) for the saved-view request and response contract.

**Why `GET /api/v1/auth/me` returns effective permissions.** The UI needs them to hide
buttons and routes. If the frontend obtained them from `GET /api/v1/roles`, that endpoint
would have to be available to everyone, exposing the entire organization catalog. With
effective permissions in `me`, `GET /roles` remains restricted to administrators.

**Why password changes have a dedicated endpoint.** The frontend could call Supabase
Auth to change the password, but then nothing would clear
`profiles.must_change_password`, and the flag would keep telling the user to change a
password they already changed. The backend receives the request, verifies the token,
confirms the change, and clears the flag in the same operation.

### 7.0 Analysis lifecycle

`[DECIDED]` **Six steps, six endpoints, and no endpoint with two meanings.** This design
avoids using `POST /api/v1/documents` both to create the document and to submit its
result. Operations with different permissions and preconditions do not share a route.

| # | actor | Endpoint | Action |
|---|---|---|---|
| 1 | Client | `POST /api/v1/documents` | Registers the document (name, hash, pages, size). Creates it with `in_progress` status and returns the private path |
| 2 | Client | `PUT` to Supabase Storage | Uploads the PDF **directly** to the private bucket. The PDF does not pass through the function |
| 3 | Client | `POST /api/v1/documents/{id}/file` | Confirms the upload. The backend verifies the Storage object and saves `file_path` |
| 4 | Client | `POST /api/v1/jobs` | Opens an analysis job for the document. Returns `job_id` |
| 5 | Client | `POST /api/v1/jobs/{id}/progress` | Reports progress and activity log while the pipeline runs |
| 6 | Client | `POST /api/v1/documents/{id}/analysis` | Registers the result. It is validated against the template schema and persisted in **a single transaction** |

Step 6 also closes the job: the document and job are marked `completed`, and the server
calculates `duration_ms`. All within the same transaction.

**Why the result is not submitted in step 1.** Step 1 happens **before** the file exists:
it is not yet known whether the analysis will succeed. Submitting the result there would
require the document to exist before knowing whether it could be processed.

**Why the job is opened separately (step 4, ADR-47).** A document and a job are not the
same thing: the document is the input, and the job is the process. Reanalysis (ADR-25)
creates a new job for the same document. If a job were created when registering the
document, reanalysis would require creating another document.

**Reanalysis (HU-10, ADR-48) repeats steps 4–6, with two differences.** The job is new
and has a different type, and the PDF comes from the bucket rather than the user's device:

| # | actor | Endpoint | Action |
|---|---|---|---|
| 0 | Client | `GET /api/v1/documents/{id}/reanalysis` | Reports whether reanalysis is available and, if not, why. Read-only: the UI queries it to **offer** the action, not to determine whether it can run |
| 4' | Client | `POST /api/v1/documents/{id}/reanalysis` | Opens a reanalysis job (`type = 'reanalysis'`) and returns `job_id`. Requires an archived document, no active job, a previous analysis, and a current template different from the original analysis template |
| 5' | Client | `GET /api/v1/documents/{id}/download` | Requests a signed URL and **downloads the PDF from the private bucket**. The bytes do not pass through the function |
| 6' | Client | `POST /api/v1/documents/{id}/analysis` | Registers the result, as in step 6 |

Step 6' uses the **same** analysis endpoint: reanalysis is a new analysis, not an edit of
the previous one. The response additionally includes `comparison`: findings that persist,
are new, or disappeared, matched by `key` (ADR-49), and an informational warning when
the number of detected fields decreases.

### 7.1 Envelope

```json
{
  "success": true,
  "message": "Analysis registered",
  "data": { "id": "...", "status": "completed" },
  "errors": null,
  "timestamp": "2026-11-27T12:00:00Z"
}
```

The HTTP status belongs in the status line and header, not in the response body.

### 7.2 Pagination

```json
{
  "data": [],
  "page": 1,
  "size": 20,
  "total": 47,
  "totalPages": 3,
  "hasNext": true,
  "hasPrevious": false
}
```

`page` defaults to 1, `size` defaults to 20, and the maximum is 100. Values are **clamped**,
not rejected.

---

## 8. Security

| Aspect | Decision | Status |
|---|---|---|
| Authentication | **Supabase Auth issues the JWT; the backend validates it** | `[DECIDED]` |
| Authorization | Postgres RLS + **granular roles and permissions** checked in the use case | `[DECIDED]` |
| User administration | Create, assign roles, and deactivate users from the app through a **user-administration adapter**, the only adapter authorized to use `service_role` | `[DECIDED]` |
| Password hashing | Handled by Supabase Auth. Not applicable in this project | `[DECIDED]` |
| Revocable sessions | Handled by Supabase Auth. Not applicable in this project | `[DECIDED]` |
| Secrets | Environment variables. No usable default values. Startup fails if a required value is missing | `[DECIDED]` |
| CORS | Per-environment allowlist; never `*` with credentials | `[DECIDED]` |
| File uploads | Validate actual type (magic bytes), size limit, and sanitized filename | `[DECIDED]` |
| Logs | Never log document content or extracted text | `[DECIDED]` |

Required environment variables:

| Variable | Default | Notes |
|---|---|---|
| `SUPABASE_URL` | none | Also defines the JWT issuer: `{SUPABASE_URL}/auth/v1` |
| `SUPABASE_ANON_KEY` | none | Public key for the frontend |
| `SUPABASE_SERVICE_ROLE_KEY` | none | Backend only. Never use in the frontend |
| `SUPABASE_JWT_SECRET` | none | Only for projects with symmetric keys (HS256). New projects use JWKS |
| `SUPABASE_JWKS_URL` | `{SUPABASE_URL}/auth/v1/.well-known/jwks.json` | Public keys for validating asymmetric tokens (RS256/ES256) |
| `DATABASE_URL` | none | Only for the development migration-validation script |
| `MAX_UPLOAD_MB` | `50` | Applies only starting in v2 |
| `CORS_ORIGINS` | none | Comma-separated list |
| `LOG_LEVEL` | `INFO` | |

Frontend variables (public by definition; `VITE_` exposes them in the bundle):

| Variable | Default | Notes |
|---|---|---|
| `VITE_SUPABASE_URL` | none | Same URL as the backend |
| `VITE_SUPABASE_PUBLISHABLE_KEY` | none | The public key. **Never** the `service_role` key |
| `VITE_API_BASE_URL` | `http://localhost:8000` | API base URL |

**Commit `.env.example` before the first line of code.** It is the contract between the
machine and the project: if a variable is not in `.env.example`, it does not exist. Never
commit the local `.env` file (it is already in `.gitignore`).

```
backend/.env.example
  SUPABASE_URL=https://YOUR-PROJECT.supabase.co
  SUPABASE_ANON_KEY=your-public-key
  SUPABASE_SERVICE_ROLE_KEY=your-service-key
  SUPABASE_JWT_SECRET=                      # symmetric keys only
  SUPABASE_JWKS_URL=https://YOUR-PROJECT.supabase.co/auth/v1/.well-known/jwks.json
  DATABASE_URL=postgresql://postgres:postgres@localhost:54322/postgres
  MAX_UPLOAD_MB=50
  CORS_ORIGINS=http://localhost:5173
  LOG_LEVEL=INFO

frontend/.env.example
  VITE_SUPABASE_URL=https://YOUR-PROJECT.supabase.co
  VITE_SUPABASE_PUBLISHABLE_KEY=your-public-key
  VITE_API_BASE_URL=http://localhost:8000
```

### 8.1 What `/health` and `/ready` do

`[DECIDED]` **These are two separate probes and cannot be combined.** One route cannot
serve both purposes: the container `HEALTHCHECK` and service readiness require opposite
criteria.

| Probe | What it checks | Response | Caller |
|---|---|---|---|
| `GET /health` | The process | Always 200 | The container `HEALTHCHECK`, which checks only the exit code |
| `GET /ready` | The database and schema | 200 or **503** | The orchestrator, to stop sending traffic |

`/health` **does not query the database**. If it did, a Supabase outage would make the
orchestrator repeatedly restart a perfectly healthy FastAPI container.

`/ready` **does** query it, using a public view that confirms the database responds and
the migrations have been applied:

```sql
-- Public view: exposes no business data.
create or replace view public.health
with (security_invoker = true)
as
  select
    (select count(*) from public.roles) as roles_loaded,
    (select count(*) from public.permissions) as permissions_loaded;
```

`GET /ready` returns **200** if the query returns rows and the roles are loaded, and
**503** if Supabase is unavailable or the schema has not been applied. It does not use
`service_role`: the view is readable by everyone and contains no user data. The view
reads with the privileges of the **querying role** (`security_invoker`), so the two
catalogs it counts are readable by `anon`: they are system reference data with no
personal data, which the interface already shows to a signed-in user (ADR-86).

Both return the API envelope. A health check that always returns 200 is useless: it cannot
distinguish "everything is fine" from "the database is unavailable." But one that depends
on the database is worse: it restarts healthy processes.

---

## 9. Deployment

`[DECIDED]` Deployment is organized into tiers, each with its own platform and scaling
model. This separation is not cosmetic: it allows one tier to migrate without affecting
the others.

| Tier | Component | v1 platform | Portable alternative |
|---|---|---|---|
| 1 | Vue frontend (static) | Vercel (static build) or any CDN | Cloudflare Pages, Netlify, Nginx |
| 2 | FastAPI (stateless) | Vercel Functions (Python runtime) | Cloudflare Workers, Fly.io, Docker on any VPS |
| 3 | Data, identity, and files | Supabase (Postgres + Auth + RLS + PostgREST + Storage) | Self-managed Postgres + custom Auth |
| 4 | ETL worker with hosted LLM | **Not deployed in v1** | Docker on Cloud Run / Fly.io, if hosted mode is added later |

### 9.1 What "Docker makes migration easier" means

`[DECIDED]` A `Dockerfile` and `docker compose` are maintained for the development
environment and tier 4. **Vercel does not run Docker containers in production**: the Vercel
Python runtime builds from source code. The Dockerfile serves two specific purposes:

1. **Reproducible local environment**, matching production without relying on the
   developer having Python and dependencies correctly installed.
2. **A documented path to a private server.** If hosted mode is added or something needs
   to move later, the worker image already exists and has been tested.

**Tier 4 is not deployed in v1.** Since the LLM runs in the browser (ADR-06), v1 has no
worker, queue, or model server. Everything fits into three tiers: Vercel for the frontend
and API, Supabase for data. This also means **v1 has no costly single point of failure**:
no GPU, dedicated memory, or queue that could be lost.

### 9.2 The backend portability lever

`[DECIDED]` Tier 2 communicates with tier 3 **over HTTP, not through a TCP connection to
Postgres**. Specifically, it uses the Supabase REST API (PostgREST), forwarding the user's
JWT.

This is not a minor detail; it makes migration to Cloudflare Workers straightforward:

- A backend that speaks SQL over TCP depends on `asyncpg` and a persistent socket: it
  **does not** run on Cloudflare Workers (Pyodide), and requires infrastructure that keeps
  connections open.
- A backend that speaks HTTP to Supabase is **stateless, HTTP in and HTTP out**: it runs
  unchanged in Vercel Functions, Cloudflare Workers, Fly.io, or a Docker container.

Consequences to accept:

- **PostgREST does not support multi-statement transactions.** The atomic operation
  "create document + N chunks + analysis" is handled by a **Postgres function**
  (`security definer`, with its own RLS checks) invoked through RPC. The transaction lives
  in the database, where it belongs.
- **Migrations are applied with the Supabase CLI**, not Alembic. Use `supabase db push`
  for deployment and `supabase db reset` locally. See ADR-32.
- RLS filtering continues to work: when the backend forwards the user's
  `Authorization: Bearer` token, PostgREST uses it to evaluate policies. This is the
  correct mechanism.

### 9.3 Platform limits that constrain the design

`[DECIDED]` Vercel limits were checked against the official documentation on 2026-11-27.
These are the limits that constrain the design:

| Limit | Value | Effect on this project |
|---|---|---|
| Maximum function duration | 300 s by default on all plans (Fluid compute); 800 s maximum on Pro/Enterprise; 1800 s in extended beta | The API receives only precomputed results, which fit comfortably. **A 100-page ETL does not fit in the function** |
| Request body size | 4.5 MB by default; up to 20 MiB in public beta with Fluid compute and `VERCEL_SUPPORT_LARGE_REQUEST_BODY=1` (Node, Python, Bun) | The analysis result (chunk JSON + summary) fits in 4.5 MB. **The PDF does not**, reinforcing that it should not be uploaded there |
| Response body size | 4.5 MB, exempt for streaming | The paginated list fits |
| Memory | 2 GB / 1 vCPU on Hobby; up to 4 GB / 2 vCPU on Pro | Sufficient for the API |
| Persistent workers | Vercel Daemons in public beta (Celery, BullMQ) | The ETL worker **does not** run on Vercel; it runs in a container. The queue can live in Supabase using `pgmq` |

The 4.5 MB limit actually confirms the design: the PDF **must not** travel to the server
on the primary path.

### 9.4 Queues and asynchrony

`[DECIDED]` **V1 has no server-side queue.** Analysis runs in the browser; the client
reports progress to the endpoint, and the `jobs` table tracks status. Asynchrony is
provided by the Web Worker and client-side queue (see section 6.7).

If hosted mode is added later, the queue will use `pgmq` inside Postgres: each message
contains `job_id` and `document_id`, and the worker consumes messages from there.

Why use the database rather than Redis if that time comes:

- **One fewer component.** Redis would be an additional service to deploy, monitor, and
  back up, just to move messages that Postgres can already store.
- **Transactional consistency.** The message can be inserted in the **same transaction**
  that creates the `job`. With Redis, the message could exist without the job, or the
  job without the message. That delivery failure may go unnoticed until someone loses an
  analysis.

The **worker**, however, does need a persistent process: that is why it runs in a
container (tier 4), not in Vercel Functions.

V1 does include **lazy expiration** for abandoned jobs (for example, when a tab closes
mid-analysis): when someone queries a job, document, or job list, any job that has not
reported a heartbeat for more than two minutes is marked `interrupted` in the same
operation. This is an inexpensive, indexed `update` and does not depend on a Vercel plan
with frequent cron runs. See ADR-24.

### 9.5 Deployment profile: the free demo

`[DECIDED]` The first deployment targets **free plans** so the product can be demonstrated
at no cost. ADR-21.

| Component | Plan | Relevant limits |
|---|---|---|
| Frontend + API | Vercel Hobby ($0) | 100 GB transfer, 1M invocations/month, 4 CPU-hours/month, 100 deployments/day |
| Data | Supabase Free ($0) | 500 MB database, **1 GB file storage**, 50 MB maximum per file, 50,000 MAU |
| Model | In the browser ($0) | No variable inference cost |
| Email | Supabase included SMTP ($0) | **2 emails per hour**, and only to team email addresses |

**Three limitations to know before the demo, not during it:**

1. **Supabase Free pauses the project after one week of inactivity.** Data is not lost, but
   the API returns errors until the project is manually restored from the dashboard. For a
   live demo, restore it **before** presenting.
2. **The included SMTP is not suitable for user registration.** It allows two emails per
   hour and only to team addresses, so a test user with a real email receives nothing.
   During the demo, create users in the Supabase dashboard or configure a custom SMTP
   provider (Resend has a free plan with 3,000 emails/month).
3. **Vercel Hobby is for personal or non-commercial use.** If the demo is part of paid
   work or the customer pays for it, the Pro plan applies. This is a terms limitation, not
   a technical one.

**Cost when the project is in production:** Vercel Pro ($20) + Supabase Pro ($25) =
$45/month, plus the email provider. The model **does not** change: it runs on the user's
device, so **the number of users does not affect the cost**. That is what makes the demo
inexpensive to present and the project inexpensive to operate.

**How to migrate if the customer wants something else.** Each component has a port:

| If the customer wants... | Implement... | What changes |
|---|---|---|
| Their own S3 or SFTP | `S3Storage` / `SFTPStorage` | The adapter. No use case |
| A hosted model under contract | `AnthropicModelEngine` (or another provider) | The adapter. **And an ADR**: the privacy posture changes |
| Another deployment target | A new `main.py` | Composition. Adapters remain unchanged |
| Their own Postgres | Not `Storage...`: a `SQLRepository` | The data-port implementation |

This is why hexagonal architecture was chosen: **each of these decisions requires a new
file, not a new project**.

---

## 10. Architecture Decision Records (ADRs)

| ID | Decision | Date | Status | Rationale |
|---|---|---|---|---|
| ADR-01 | Python 3.14.10 + FastAPI 0.165.0 + Vue 3.5.46 | 2026-11-27 | Accepted | Current, stable combination; versions verified against PyPI, npm, python.org, and Vercel runtimes. Exact pins are listed in section 1.0 (ADR-27 and ADR-28) |
| ADR-02 | Hexagonal core (ports and adapters) | 2026-11-27 | Accepted | Three interchangeable outbound adapters and two pipeline execution modes. Decide before writing code because reversal is expensive |
| ADR-03 | Frontend: Vue 3.5.46 + Vite + TypeScript + Pinia | 2026-11-27 | Accepted | Explicit correction of React in the original document |
| ADR-04 | HTTP data access (PostgREST) instead of TCP to Postgres | 2026-11-27 | Accepted | Makes the backend stateless and portable to Cloudflare Workers without changes. Atomicity is handled by Postgres functions (RPC) |
| ADR-05 | Authentication: Supabase Auth issues tokens; the backend validates them | 2026-11-27 | Accepted | A single identity source. Removes password hashing and a custom session table from scope |
| ADR-06 | The user's browser is the primary execution environment for the LLM | 2026-11-27 | Accepted | Maximum privacy (the document stays on the device), zero GPU cost, and compatibility with Vercel: no heavy server-side ETL. DP-11 confirms this: without a hosted model, v1 needs no GPU, worker, or server queue |
| ADR-07 | Tiered deployment: Vercel (frontend + API), Supabase (data), Docker (local environment) | 2026-11-27 | Accepted | Vercel does not run Docker in production; the Dockerfile provides local reproducibility and a path to a private server |
| ADR-08 | Derive chunk size from the model's context window | 2026-11-27 | Accepted | WebLLM models have a 4K context window; 10 pages exceed it |
| ADR-09 | Use hierarchical Reduce | 2026-11-27 | Accepted | With 3-page chunks, 100 pages produce about 50 summaries, which do not fit in 4K |
| ADR-10 | The analysis queue runs on the client (Web Worker); the server tracks state only | 2026-11-27 | Accepted | The LLM runs in the browser, so there is no server queue. `pgmq` is documented for a possible hosted mode but is not built in v1 |
| ADR-11 | Digital documents with text layer; without OCR in v1 | 2026-11-27 | Accepted | A scanned PDF is marked as an explicit error, never as an empty analysis |
| ADR-12 | Granular roles and permissions system, with the matrix in data | 2026-11-27 | Accepted | The stated goal is to control what information each user sees. The matrix in tables allows adding permissions without deploying |
| ADR-13 | User administration from the app, via a management adapter | 2026-11-27 | Accepted | Creating and assigning roles is part of the scope. The `service_role` is confined to that adapter, with the documented exception |
| ADR-14 | Tracking work on table `jobs`, with heartbeat to detect abandoned jobs | 2026-11-27 | Accepted | The analysis is long: progress, duration and log are needed. The queue is not from the server, but the state is from the server |
| ADR-15 | The result is a JSON of block summaries + executive summary, delivered by DTO | 2026-11-27 | Accepted | It is the artifact that consumes the UI today and that will be the RAG index in the future |
| ADR-16 | The default model can be changed from the engine configuration panel | 2026-11-27 | Accepted | A panel with model and parameter selector, with automatic detection of the equipment capacity as a suggestion |
| ADR-17 | Visibility is determined by permission, not a fixed rule of "own" or "organization-wide" | 2026-11-27 | Accepted, updated by ADR-67 | The matrix in data allows the policy to be controlled. ADR-67 fixes that analysts and auditors see and download the whole portfolio of their organization; the isolation between organizations remains in RLS. The change comes from upstream commit `25e02a9` |
| ADR-18 | User registration from the app, with auto-generated password sent by email and subsequent confirmation | 2026-11-27 | Accepted | Explicit user requirement. Requires a mail port and the limited exception of `service_role` already documented |
| ADR-19 | No hosted mode in v1 | 2026-11-27 | Accepted | The target user is administrative staff: they are not going to install an LLM or have a GPU. Consequence: v1 does not need a GPU, nor a worker, nor a queue on the server |
| ADR-20 | The documents are archived in Supabase Storage, in a private bucket, uploaded directly from the browser | 2026-11-27 | Accepted | Vercel cannot persist files (read-only file system, `/tmp` ephemeral) and its request body reaches 4.5 MB. Supabase Storage is already in the stack, it shares the JWT and the RLS, and makes the transition to S3 or SFTP from the client another adapter |
| ADR-21 | The first deployment uses free plans (Vercel Hobby + Supabase Free) | 2026-11-27 | Accepted | Allows you to show the product without expense. The three limitations of the free plan (inactivity pause, SMTP of 2 emails/hour, non-commercial use in Hobby) are documented so that they are anticipated and not discovered live |
| ADR-22 | Default retention: documents are retained until the owner or an admin deletes them, without automatic expiration | 2026-11-27 | Accepted | It is the least imposing assumption for the demo. It is changed by the client's decision when its policy and legal basis are known. **Not a final retention policy** |
| ADR-23 | The LLM engine, storage, and deployment are interchangeable by design; a hosted model provider requires its own ADR | 2026-11-27 | Accepted | The client may have a contract with a model provider, or their own S3 or SFTP. The ports allow it; what changes is the adapter. A hosted engine changes the privacy posture, so it is not a default: it is explicitly activated and documented |
| ADR-24 | The abandoned job is marked `interrupted` by **lazy expiration**, not by a `cron` | 2026-11-27 | Accepted | Without a status that distinguishes “abandoned” from “in progress,” a document is left in a limbo that the user sees as “in progress” forever. The detection cannot be on the client: the client who closed the tab cannot mark anything. And you can't depend on a frequent `cron`: Vercel Hobby runs the cron once a day and an expression every 2 minutes fails the deployment. The lazy expiration marks the work the first time someone looks at it, which is when it matters. HU-08 closes |
| ADR-25 | The reanalysis preserves the previous analysis in a history table and updates the current one | 2026-11-27 | Accepted | "Do not overwrite" is an empty promise if there is nowhere to keep the old thing. The separate table avoids relaxing the `unique` from `document_analyses` and leaves the history in its own shape. Closes HU-10 and the missing part of DP-13 |
| ADR-26 | The reanalysis is requested by its own endpoint and the file travels from the private bucket to the browser, never through the backend | 2026-11-27 | Accepted | Reusing `POST /documents` for reanalysis would mix two operations with different permissions and preconditions. And the PDF cannot pass through the function: the request body reaches 4.5 MB. HU-10 closes |
| ADR-27 | Stack versions are pinned with exact pin, verified against official records | 2026-11-27 | Accepted | An open range ("FastAPI ^0.165") is broken in production, not in `pyproject.toml`. The table in section 1.0 is the only source: if a version changes, the table **and** this ADR is updated in the same commit |
| ADR-28 | The stack pin conforms to what the deployment platform supports, not the latest published version | 2026-11-27 | Accepted | Python 3.15.2 and TypeScript 7.0.2 are the latest versions of their respective registries, but **Vercel Functions does not offer Python 3.15** and **TypeScript 7 breaks `vue-tsc`**. Fixing the newest thing that exists is a promise that the deployment cannot keep: the error appears in the first deploy, not in the revision. See 1.0.1 and 1.0.2 |
| ADR-29 | The life cycle of an analysis is six endpoints: document, upload, file, work, progress and result | 2026-11-27 | Accepted | `POST /documents` was used both to create the document and to deliver the result: two operations with different permissions and preconditions on the same route. Furthermore, the result cannot be delivered when creating the document, because it is not yet known if the analysis will work. The document is the input, the work is the process, and the result comes at the end. See section 7.0 |
| ADR-30 | The response is 403 when the permission is missing and 404 when the row does not exist; permission is checked before row | 2026-11-27 | Accepted | Half of the documents required 403 and the other half 404, for the same case. Additionally there is a technical restriction: when RLS filters a row from another organization, Postgres returns zero rows, and the use case cannot distinguish "does not exist" from "hidden" without using `service_role`, which is prohibited. Checking permission first resolves both things: if missing, 403 without querying anything; If so, the query already applied RLS and what does not appear is 404 |
| ADR-31 | The backend validates the Supabase JWT against the project's JWKS and the logout takes effect immediately | 2026-11-27 | Accepted | The actual issuer is `{SUPABASE_URL}/auth/v1`; requiring a chain of its own rejected all real tokens. And a stateless JWT does not know that the session was closed: `signOut()` revokes the refresh token, but the access token remains valid until its `exp`. Without a record of revoked `session_id`, the "401 immediately" criterion is false. The cost is a local indexed query, versus a per-request network call that the alternative approach would make |
| ADR-32 | The migrations are pure SQL in `supabase/migrations/`, applied with the Supabase CLI | 2026-11-27 | Accepted | Alembic and the Supabase CLI are on the same footing: `supabase db reset` executes the `supabase/migrations/` SQL and deletes the `alembic_version` table, and Alembic does not know how to deploy to Supabase Cloud. Since the project already uses the CLI for the local stack, having both tools is a double source of truth. Furthermore, the CLI is the only one that knows how to apply the `storage.buckets` and `storage.objects` policies, which Alembic does not manage |
| ADR-33 | The isolation is resolved from `organization_members`, and the schema is completed with the tables that the stories already required | 2026-11-27 | Accepted | `profiles.organization_id` is a single field, but a user can belong to multiple teams: a policy that relies on the profile would give access to the other organization. And `organization_members` does not cover the case of a `analyst` without `analyses.view_all`, who would read his colleagues' documents through the PostgREST door: the permissions matrix was bypassed. The DDL, in addition, was out of sync with the histories: the audit table, the shared table, the revoked sessions table, and several columns were missing. As the scheme does not yet exist in any database, it is now corrected |
| ADR-34 | Editing an extract template creates a new version; the previous one is preserved | 2026-11-27 | Accepted | The analyzes save the template version they used. If the template were modified on the site, an analysis from three months ago would be explained with rules that are no longer the ones that were applied, and there would be no way to reconstruct what it was. Versioning also allows you to go back to a previous version. The price is a growing table, and a single active version guaranteed with a partial index |
| ADR-35 | The RLS policy support functions live in the `security` scheme, with `set row_security = off` | 2026-11-28 | Accepted | Without this, the policies are recursive: the `profiles` one calls the one that checks if the user is active, which in turn queries `profiles`. Postgres aborts with `stack depth limit exceeded` and, when a policy fails on error, the row is **not** filtered: the isolation is silently overridden. Moving the functions to another schema is not enough, because a `security definer` continues to trigger the policies of the tables it queries (`authenticated` does not have `BYPASSRLS`). `set row_security = off` makes the function owner read the raw data, without reevaluating the policy. Verified on 2026-11-28 against the local base |
| ADR-36 | The RPC functions are moved out of the scope of the `anon` role, and `FORCE ROW LEVEL SECURITY` is enabled on all 17 tables | 2026-11-28 | Accepted, **partially surpassed by ADR-37** | `public` is the schema that the Data API exposes, and the `anon` role (the one that handles tokenless requests) can call any `public` function for which it has `EXECUTE`. The five RPC functions were `security definer`, so they were executed with the owner's privileges (`postgres`, with `BYPASSRLS`) and **the RLS did not protect them**: it was not the RLS who decided, it was the function. Verified 2026-11-28: `revoke_session` allowed a sessionless visitor to revoke the session of any user who knew their `session_id` (which travels on the JWT). They moved out of the scope of `anon` and `FORCE ROW LEVEL SECURITY` was activated, which makes the RLS also apply to the owner of the tables. **What did not work: moving them to the `security` scheme turned out to be incompatible with the HTTP invocation** (see ADR-37) |
| ADR-37 | Business RPC functions revert to the `public` schema, with `EXECUTE` revoked to `public` and `anon`, and only for `authenticated` | 2026-11-28 | Accepted | ADR-36 moved the five RPCs to the `security` scheme to get them out of the scope of `anon`. The side effect was that **they stopped being callable by HTTP**: PostgREST only resolves functions of the schemas it exposes, and its default list is `public`; path `rpc/<name>` does not accept the scheme. Verified on 2026-11-28 in the cloud: `POST /rest/v1/rpc/my_permissions` replied `PGRST202`. The two alternatives that do not touch the code (`extra_search_path` and `db_schemas` in the panel) were discarded because they depend on a manual intervention that is not in the repo: a `supabase db reset` or a new project loses them, and this project deploys through versioned migrations (ADR-32). They return to `public` with the ACL closed. The key to the ACL is that you have to revoke **`anon` explicitly**, not just `public`: a privilege granted directly to a role survives a `revoke` made on the role from which it inherits. Verified on 2026-11-28 locally, where with `revoke` only on `public` the ACL of the five remained `{postgres=X,anon=X,authenticated=X,service_role=X}` and `set role anon` executed them without error. The linter warning 0029 (`authenticated_security_definer_function_executable`) is accepted as intentional: the linter remediation itself tells the function to be moved outside the exposed schema **only if logged-in users should not be able to call it**, and here they should be called. The real protection is not the ACL but rather each function checks the membership in its body (`auth.uid()`, `security.user_has_permission(...)`) |
| ADR-38 | The frontend design system is its own document, with the blue and white palette in two modes, without glassmorphism and with the restricted radius | 2026-11-28 | Accepted | The frontend was without any design specifications: the views were written with single Tailwind classes and each screen came out different. Without a written reference, the result looks like a bunch of screens stuck together, and design constraints (which the product doesn't want) are lost in the first screen that is done in a hurry. The document is [`FRONTEND-ARCHITECTURE.md`](FRONTEND-ARCHITECTURE.md). Four decisions that go into it: **glassmorphism is prohibited** (depth is built with 1 pixel edges, not with shadows or translucency); **corner radius is restricted, not prohibited** (everything that contains information goes with a straight corner, and only the avatar, switch knob, status point, badge, and progress bar ends are rounded); **the palette is blue and white, in two modes: dark and light**, designed at the same time and not one after the other; and **the mode does not follow the operating system**, because it is the project's decision and not the team's preference (the default is dark). The mechanism that makes the radius rule verifiable is technical: in Tailwind 4, `rounded` resolves to `var(--radius)` and scales `rounded-sm` to `rounded-4xl` to its own variables, so **setting the scale to zero** within the `@theme` block causes any radius utility to default to producing a straight corner, and the allowed cases use tokens own (`--radius-insignia`, `--radius-barra`) plus `rounded-full`, which is a static Tailwind value and does not depend on scale. The rule is like this **by construction**, not by convention: a `rounded-lg` copied from another project produces a square, not a design error. Brand blue, on the other hand, **cannot have a single token**: verified on 2026-11-28 with the WCAG contrast calculation, no blue color meets the four thresholds at the same time (4.5:1 as text on a dark background, 4.5:1 as text on a light background, 4.5:1 with white on top, 4.5:1 with black on top), so the blue is divided into `--color-primario` (button background) and `--color-primario-text` (blue text) |
| ADR-39 | The effective permissions are resolved in the application, based on the semantics that already existed in the database | 2026-11-28 | Accepted | The roles and permissions matrix, and the semantics of resolving it, were already in the scheme since migrations 002 and 003: deny by default, active account, active organization. What was missing was the application side, which only knew how to ask for a yes or no permission. The decision is to resolve **the set** of permissions once per request and travel it in the audit context, rather than asking in each use case: the permission is checked in the use case (ADR-30), but reading the array once per request avoids a query for each check and makes the set a data, not a sum of yes or no. Reading the catalog supports **two** permissions (`organization.manage` or `users.manage`) because assigning a role requires reading it, and with only one, the user administrator could not assign a role that did not yet have members; the writing of the catalog does require the most restrictive |
| ADR-40 | Account management is the only backend adapter with `service_role`, and business data is written with the actor's JWT | 2026-11-28 | Accepted | Creating an account at the identity provider and locking it at the provider cannot be done with the user's JWT: they are administration operations. Until now the service key did not appear anywhere in the backend, and `AGENTS.md` already said it: only the user administration adapter can use it. That adapter is `adapters/supabase/admin.py`, and its scope is limited to what cannot be done any other way: the rest (profile, membership, organization) is written with the actor's JWT, and RLS authorizes it. The underlying reason is the same as ADR-05: with the service key, RLS does not apply and isolation by organization is only in the application code, which is exactly where it is not wanted |
| ADR-41 | The engine configuration is saved on the server, with user and organization scope, and the block size is derived from the model window | 2026-11-28 | Accepted | The engine runs in the browser (ADR-06), but its configuration is saved on the server: this is what allows the team to use the same policy without configuring each person's computer. The block size **is calculated and not written**: it leaves the model context window with the `SKILL.md` 10.2 formula, without magic numbers, and the client who sends it sees it ignored. If the client wrote it, a client with an old version could leave the configuration in an impossible state, and the bug would appear at runtime, far from where it was configured. The precedence is user, then organization, then defaults, and the response says **where** each value comes from. A model that does not fit on the computer **is saved with a warning** and is not an error: WebGPU does not expose the VRAM, the detection is an estimate, and an error would leave the user without engine |
| ADR-42 | The fourth level of the text scale is a neutral gray by mode, and the shell is the only one that declares the `main` and its padding | 2026-11-28 | Accepted | The visual review of the frontend (PR #23 leaves the design system; this one fixes it) found two things that the tester couldn't see. The first: **`--color-text-4` did not comply with WCAG AA in either mode**. The token was worth `#6B7F9B` in both, and gave 3.03:1 to 4.43:1 on the surfaces where it is used (side section titles, shell footer, field help text). The verifier did not detect it because the contrast check read `--mode-text-3` and not `--mode-text-4`: the token was not "by mode", so it escaped the pattern. The decision is that **the fourth level of the scale is a neutral gray per mode** (`#A3A3A3` in dark, `#4D4D4D` in light), and not a duller blue. The reason is calculated: a blue family that still meets 4.5:1 on `--color-surface-3` falls within the perceptual range of `--color-text-3`, so the two levels read the same, and an invisible fourth level is not a scale. A neutral gray has zero tint and is distinguishable from a dull blue. Verified on 2026-11-28: 4.92:1 in dark and 8.45:1 in light on the lightest surface of each mode, which is the worst case (`surface-3` in dark, `surface` in light). This forces a check by the verifier that is **not** resolved by the contrast ratio, because gray and blue almost have the same luminance (ratio ~1.00:1) and what distinguishes them is the tint: the verifier measures the tint (blue channel minus red channel) and requires that the tint of `text-4` be less than that of `text-3`. The second: **three screens declared their own `<main class="p-5">` within the `AppShell`**, which the `<main>` already provides with its 20 px padding. The error is not seen on a single screen: the content looks fine, but with 40 px of padding, and the difference between two adjacent screens is what gives it away. The rule is that the shell is the only one that declares the `main` and its padding; authenticated displays put their content on a `<div>`. You publish them (access, credential change) if they declare it, because they do not live inside the shell |
| ADR-43 | The login screen is divided into two columns, and the information panel presents verified product facts | 2026-11-28 | Accepted | The login screen was a two-field, 384 px form centered on a 1440 px screen: 73% of the screen was empty, and the form was stuck to the top edge. It looked generic, rather than like the entry point to a product whose differentiator is document privacy. The decision is to split it into two columns: an **information panel** on the left (46%) with `--color-surface` background and a 1 px right border, and the **login column** on the right with the brand, theme switch, and form. The form **does not grow**: it remains 384 px. The problem was not form width but the absence of anything else to see. The panel contains **verified facts, not marketing copy**: the three points in `docs/PRODUCT-CONTEXT.md` section 3 (analysis runs in the browser, documents are not sent to third-party APIs, and the file is archived in private storage). No figures, promises, or adjectives. An access panel promising something the system does not deliver is worse than a blank panel: the critical privacy requirement is this product's differentiator, and the login screen is where users decide whether to trust it. On narrow screens the panel **is hidden** (`hidden lg:flex`), because there is no room for two columns and stacking the panel would push the form out of view. The privacy notice below the form remains, presenting the same information where the user makes the decision. The panel has square corners and a 1 px border like other surfaces: it is a bounded region, not a floating card |
| ADR-43 | The login screen is divided into two columns, and the information panel says verified facts about the product | 2026-11-28 | Accepted | The login screen was a two-field 384px form in the center of a 1440px screen: 73% of the screen was empty, with the form stuck to the top edge. It is seen as a generic form, not as the entry to a product whose differential is the privacy of the document. The decision is to split it into two columns: an **information panel** on the left (46%) with `--color-surface` background and 1 px right border, and the **access column** on the right with the brand, the mode switch and the form. The form **does not grow**: 384 px, as before. What was missing was not the width of the form, it was that there was nothing else to look at. The content of the panel is **verified facts, not marketing copy**: the three points of `docs/PRODUCT-CONTEXT.md` section 3 (analysis occurs in the browser, there is no submission to third-party APIs, the file is archived in private storage). There are no figures, no promises, no adjectives. The underlying reason is that an access panel that promises something that the system does not deliver is worse than a blank panel: the critical privacy requirement is the only thing that differentiates this product, and the access screen is where it is decided whether the person enters trusting it. On a narrow screen the panel **disappears** (`hidden lg:flex`), because there is no width for the two columns and an inadvertently stacking block pushes the form out of view; The privacy notice at the bottom of the form is maintained, which is the same information at the point where the person decides. The panel has a straight corner and a 1 px border, like the rest of the surfaces: it is a region with a limit, not a floating card |
| ADR-44 | HU-06 signs the uploads with S3 presigned 900 seconds and the session JWT, keeping the browser as a direct client of Storage | 2026-11-29 | Replaced by ADR-45 | `createSignedUploadUrl` of the REST SDK has a fixed expiration of 2 hours; The S3-compatible protocol allowed TTL 900 s and RLS with user JWT. It is kept as history and the `supabase_s3.py` adapter is not deleted, but is no longer part of the active path by subsequent user decision |
| ADR-45 | HU-06 uploads to the Supabase bucket from the native SDK, with JWT and RLS; S3 is preserved but inactive | 2026-11-29 | Accepted | The user confirms using `supabase.storage.from('documents').upload()` with the browser Auth session, without S3 provider or S3 credentials. This eliminates operational dependency on the S3 protocol and any temporary upload URLs; the `documents.analyze` permission, the object prefix and the existence of a registered document are required in RLS. The S3-compatible adapter and `botocore` are kept intact for a future alternative, without including them in the flow or requiring their variables. Confirmation and signed one-hour download link are preserved |
| ADR-46 | HU-06 allows you to rewrite and read the object of your own document that is not yet archived, so that retrying the upload does not end up in a backwater | 2026-11-29 | Accepted | The object always goes to the same path (`{document_id}.pdf`). If the upload worked and the confirmation failed, or if the upload was interrupted midway, the retry hit "object already exists" and the document was recorded unarchived forever (CA-10, SP-04, EC-06). The `files_update` policy requires the same permission, prefix, and unfiled registered document as the push policy; The `files_read` policy is extended so that the commit, which only requires `documents.analyze`, can read the metadata of the object itself. `file_path IS NULL` is the condition of both: an already archived document is never rewritten |
| ADR-47 | The job is created when analysis starts, not when the document is registered | 2026-11-29 | Accepted | The document may be archived and left unanalyzed; the job represents a specific run and HU-10 must be able to create a new one for the same document. Creating jobs during HU-06 would leave jobs without an execution and would force document registration to be treated as if it always started the pipeline. The HU-08 flow creates the job and returns `job_id`; HU-07 reports progress and final persistence closes that job when present |
| ADR-48 | Reanalysis opens its own job, with `type = 'reanalysis'`, and its own RPC | 2026-11-29 | Accepted | The `open_job` RPC rejects documents in `completed`—precisely the ones eligible for reanalysis—and creates jobs with a fixed `type = 'analysis'`. Adding a type parameter would combine **two sets of opposite preconditions**: initial analysis opens a job for a document that is not yet complete, while reanalysis opens one for a completed, archived document. A function mixing both rules would hide the exceptional case in an `if`; separate functions state their behavior clearly and can be reviewed independently. The distinct type also makes the history readable: without `type = 'reanalysis'`, a reanalysis job would be indistinguishable from the original, and the `jobs` table would not show that the document was processed again (CA-03). The previous job is untouched: `save_analysis` only closes jobs in `queued` or `in_progress` |
| ADR-49 | The comparison of two analyzes of the same document is calculated on the server, matching risks by `key` | 2026-11-29 | Accepted | The `key` of a risk is opaque and only makes sense within the analysis that produced it (`docs/ANALYSIS-RESULT-CONTRACT.md` section 3): matching it between two analyzes **of the same document** is exact, and matching it between different documents means nothing (CA-13). That is why the comparison is calculated on the server, in pure code, reading the current analysis and the history entry that replaced it, and never on the client: the client is not a trust boundary. It is **informative**: it warns that the number of detected fields has dropped (CA-07) and that the templates are different (CA-12), but it does not block or revert; who decides about the document is the user. **What is a detected field** is not decided by the HU, because the specific fields are defined by the client (PP-13): the applied assumption is the number of keys different from `data` (the fields defined by the template) with a value different from `null` in at least one risk of the analysis. It is an accountant with the current generic template and explains the notice in words |
| ADR-50 | The identity of a template is (organization, name), and a single active version is guaranteed by a partial unique index in the database | 2026-11-29 | Accepted | The version is a **column of the same table**, not a separate table: each edition inserts a row with `version = previous + 1` and the previous ones remain with `active = false`. The problem is that there is no column that groups the versions, so the name is what groups them, and the name **cannot be changed** when editing. The uniqueness of the active version cannot be left in the code: two administrators editing at the same time would leave two active versions, and the partial index resolves it in the database. The index also covers system templates (null `organization_id`) with `coalesce`, because in Postgres `NULL != NULL` and two system templates with the same name could coexist actively. One row per version, instead of a JSON of versions, is what allows indexing, asking "which analysis used version 3" with a simple query and guaranteeing uniqueness without triggers |
| ADR-51 | Editing a template is an atomic Postgres operation: an RPC that deactivates the old version and inserts the new one | 2026-11-29 | Accepted | Deactivate and insert are two writes that depend on each other: if the insert fails, the template is left **without any active version** and the analysis starts to fail with 422 without anyone knowing why. The backend does not open TCP transactions (`SKILL.md` 6.1), so the atomicity is in the function: a `security definer` RPC that does both, checks the permission in its body and has the ACL closed (ADR-37). Activating and deactivating a version are the same operation with a parameter, and for the same reason they go in an RPC |
| ADR-52 | An organization template **takes precedence over** the system template, whether active or not | 2026-11-29 | Accepted | The previous resolution considered only **active** templates: if an organization deactivated its template, lookup silently fell back to the system template, and the user unknowingly analyzed with a template that was not theirs. With this precedence rule, an organization that has a template but no active version receives an explicit **422** ("the organization template has no active version"), as required by the HU. If the organization has no template, the system template is used. The system template is a fallback for organizations that have not defined their own, not a silent substitute for one they have defined |
| ADR-53 | A template's schema is validated on the backend against the subset of JSON Schema supported by the engine, and the error names the rejected construct | 2026-11-29 | Accepted | The engine does not interpret `oneOf`, `anyOf`, `allOf`, `patternProperties` or `if/then/else`: a scheme that uses them seems valid and fails later, on the user's computer, in the middle of an analysis. Saving it is the cheap time to reject it (the HU says it: "a save error, not a subsequent execution failure"). And the error has to **name** the construction: an "invalid scheme" simply does not say what to correct. Validation is from the backend because the client is not a trust boundary |
| ADR-55 | The document filter offers readable versions of templates and searches for current and historical analysis | 2026-11-29 | Accepted | The original filter called for handwriting a UUID, even though the person knows the name of the template. The selector offers only visible versions used by at least one analysis and retains the exact identifier it saved; The count includes both analysis tables and the filter searches both, so a reanalysis does not eliminate the use of the previous version. Documents without analysis are not assigned to a template or appear when filtering. The query preserves the user's JWT and the RLS defines which versions and analyzes are visible. ADR-55 is used because plan `docs/IMPLEMENTATION-PLAN.md` reserves ADR-54 for the HU-13 data model |
| ADR-56 | The analyst chooses an active template for each new analysis, without changing other templates | 2026-11-29 | Accepted | The browser lists only active versions of the applicable group: those of the organization if it has its own templates; that of the system only when there are no own. The backend re-resolves the election under RLS, checking version, active status, and organization precedence before validating the result against that schema. The choice remains in the analysis and does not activate/deactivate versions. The reanalysis retains its HU-10 rule and consults the current active template. Amended by ADR-82 (2026-12-03): the browser now lists every active visible version, the generic system template included; the backend re-resolution and the precedence of ADR-52 do not change |
| ADR-57 | The file is deleted before the tombstone and the cleaning of dependencies and auditing goes in an atomic RPC | 2026-11-29 | Accepted | Storage and Postgres do not share transactions. First, the object is deleted with the actor's JWT and it is verified that it no longer exists; only then does the RPC delete the dependent rows, flag `documents.deleted_at`, clear `file_path`, and log the audit in a transaction. If Storage fails, the tombstone is not written. The owner can eliminate his own; the administrator, documents of his organization. As the document remains as a tombstone, the `ON DELETE CASCADE` FKs are not triggered and the children are explicitly deleted |
| ADR-58 | Manageable findings live in their own tables and are atomically synchronized with each analysis | 2026-11-30 | Accepted | The JSON of the analysis is immutable evidence; status, responsible person, dates, decision and notes belong to the human cycle. `risks` uses the identity `(document_id, key)`, retains its management fields during the upsert, and marks missing findings in the new analysis as undetected. The migration materializes the existing current analyses. `risk_history` is append-only; RLS inherits document visibility and RPCs check `risks.manage`. A transition machine is not set nor is the extracted content made editable, so as not to invent undefined rules or fields |
| ADR-54 | A pentest version is a PDF report represented by a document; clone creates another document and never copies findings | 2026-11-30 | Accepted | Maintaining a separate `pentests` aggregate would duplicate the metadata and would require relating documents and vulnerabilities without the client having requested to attach several PDFs to the same version. Each PDF is a report/version; Their findings are already hanging on `document_id`. The origin of a clone is in `pentest_origen_id`; the dates of the new report are captured again. Migration 032. PP-24/25 closed |
| ADR-59 | A finding's confidence may be null in the query response | 2026-11-30 | Accepted | Confidence represents a model estimate, not data present in every document. In particular, the synthetic PDF transcript does not invent a confidence value and persists it as `null`; requiring `str` in the output turned the analysis GET into HTTP 500 even though the analysis and its vulnerabilities existed. The query DTO retains `null`; the interface omits the badge when there is no value |
| ADR-60 | The visible texts of the application and HTTP messages are presented in English | 2026-11-30 | Accepted | Client requirement that the interface, backend response messages, and demo data maintain a consistent language. No selector or internationalization system is added in this HU; additional language left for future HU |
| ADR-61 | Shared tracking and external responses are separate entities, with RLS derived from the report | 2026-11-30 | Accepted | One row per follow-up allows you to save note, date, recipients and email result only once; `pentest_followup_risks` allows multiple vulnerabilities to be associated without duplicate tracking. The SMTP occurs after the logical commit and only updates its state, so the failure does not revert the history. The response PDFs are stored in a private bucket and the vulnerability association lives in its table; ADR-65 adds direct association to the pentest. Migrations 033-035. PP-26 closed. PP-27 still open for your own editable templates |
| ADR-62 | General and detailed reports are downloaded as XLSX, JSON or CSV from the authenticated API | 2026-11-30 | Accepted | It is implemented at the explicit request of the client as part of HU-13. The query uses the user's JWT and RLS, and only includes vulnerabilities detected in the current scan. The XLSX is built in memory; formulas/URLs are disabled in cells and CSV values ​​are neutralized to avoid formula injection. No internal UUIDs are exposed. In the detailed report, `Vulnerability` contains the visible discovery code if it exists (not a UUID or a copy of the title); `Title` retains the title. `Decision` translates to `Risk acceptance`/`Remediation`; `Overdue` is exported as `Yes`/`No` so that XLSX does not locate it as FALSE/TRUE. |
| ADR-63 | DeepSeek is a temporary, opt-in, local testing-only engine | 2026-11-30 | Accepted | At the user's explicit request, `deepseek-chat` is added to validate the pipeline with synthetic or non-confidential data. The user acknowledges that the inference sends extracted text to DeepSeek; The interface warns and requires confirmation when saving the configuration. The API key is only configured in the backend (`DEEPSEEK_API_KEY`), never as `VITE_*`; The proxy requires session and `documents.analyze`, does not register the prompt and forwards only inference requests. DeepSeek is not default and retiring it in the model catalog prevents it from being offered or saved. Do not enable production or use real/confidential documents. |
| ADR-66 | Temporary exception: try DeepSeek in Production only with the approved synthetic PDF | 2026-11-30 | Accepted | The user expressly authorized populating the demo and testing hosted inference. The exception is limited to `docs/synthetic/Synthetic_Vulnerability_Assessment.pdf`, the content of which is identified in the PDF itself as fictitious and not suitable for real decisions. Loading and persistence should use the normal authenticated flow (user JWT, Private Storage, and RLS); Seeder with `service_role` against the cloud or other documents is not allowed. The interface should display and require the DeepSeek sending warning. ADR-63 remains in force for any other document: DeepSeek is not enabled by default for real or confidential content. |
| ADR-64 | Pentest metadata can be edited without changing individual vulnerability management | 2026-11-30 | Accepted | `PUT /api/v1/risks/pentest/{document_id}` protected by `risks.manage` is added. Updates document metadata (service, version, name, owner and dates) using the actor's JWT and RLS. Changing the primary owner does not reassign existing vulnerabilities, because each individual owner is an independent management decision. |
| ADR-65 | PDF responses can be directly associated with the pentest or with a vulnerability | 2026-11-30 | Accepted | `risk_responses` and its existing flow are preserved; `pentest_responses`, endpoints and a different Storage folder per document are added. Both associations support multiple files and apply the same limit, `risks.manage` permission, inherited document visibility, and private access. A general response is not required to be linked to a specific follow-up. Migration 038. |
| ADR-67 | Analysts and auditors can view and download the documents of their organization | 2026-11-30 | Accepted | Confirmed in a meeting and by the user: an analysis uploaded by an administrator must be visible to the analyst. The `analyses.view_all` and `files.download` permissions are granted to the `analyst` role, the RLS boundary by organization is kept, and the listing is opened in that scope. Write permissions over other people's documents are not granted. Migration 039, upstream commit `25e02a9` |
| ADR-68 | The visible messages of the analysis and the follow-up are presented in English | 2026-11-30 | Accepted | In response to the inconsistency reported in the demo, the inference state and the follow-up stages are translated, and the closing log is written in English. Migration 040 also updates the activities already persisted |
| ADR-69 | The management views prioritize the status and leave the main actions accessible without disclosures | 2026-11-30 | Accepted | At the user's request after the demonstration, reduce the visual load for any role, without removing data or actions, or adding unnecessary clicks to the main flows. Status, responsible people, due dates, and management actions stay in view; only exports, breakdowns, and secondary filters may collapse. Score/severity is not shown in the tables because the scale is not approved for prioritization |
| ADR-70 | The history keeps the actor's display name and is presented as a read-only timeline | 2026-11-30 | Accepted | A UUID does not explain who made the change, and a label like "Status change" does not communicate the transition. `user_name` is captured on insert and remains an append-only snapshot, which avoids widening the profile read to all members of the organization and preserves the visible identity even if the profile later changes or is deleted. The interface presents previous status → new status, actor, date, and note; it does not enable history editing. Migration 041 |
| ADR-71 | The summary highlights urgency by due date and shows severity only as reported data | 2026-11-30 | Accepted | The inbox is ordered by due date (overdue first, then the nearest date, and no date last), but the rows without a date do not explain urgency. The target date is highlighted with color and a countdown: red for overdue/today/7 days, amber up to 30 days, and neutral for more distant deadlines. The extracted severity can be shown as it was reported, but it does not order or color the priority until the customer approves its rubric (PP-13). The reports are grouped in an independent collapsible section, separate from the attention panel |
| ADR-72 | The reports have their own route and the attention findings open their detail directly | 2026-11-30 | Accepted | The export in the summary distracts from the work inbox, and collapsing it adds a click without contributing to the flow. It moves to `/vulnerability/reports`, linked from the module navigation. The link of a finding includes `document_id` and `risk_id`; `/risks` opens the correct pentest and the detail of that vulnerability, avoiding searching for it manually. The API contract and the permissions do not change: it is still `documents.view`, and the detail is queried under RLS |
| ADR-73 | The Vercel route configuration lives under the project Root Directory (`backend/`) | 2026-11-30 | Accepted | Vercel has `backend/` as Root Directory and therefore ignores the `vercel.json` in the monorepo root; the API rewrites and the SPA fallback must be declared in `backend/vercel.json`, which is the file Vercel loads when building. That file carries no build commands: the root directory and the build settings are configured in the Vercel dashboard. Its rewrites send `/api/v1/(.*)` to `/api` and everything else to the SPA fallback `/index.html` |
| ADR-74 | Migrate all project-maintained content to English in one coordinated release | 2026-11-30 | Accepted; scope expanded 2026-12-01; exclusion removed by ADR-78 on 2026-12-03 | The customer requires one language across the project. Translate all source code, identifiers, module and file names, HTTP/OpenAPI contracts, SQL/RPC/RLS schema, seed data, UI copy, documentation, user stories, guides, checklists, commit messages, and user-facing responses. No Spanish-language exceptions remain. The only excluded path was `referencias/`, temporary third-party material scheduled for deletion; ADR-78 deleted it, so no path is excluded any longer. **Database strategy:** because this is a demo, the user authorizes rewriting existing migration files and recreating the database after the full translation; do not add a new migration or preserve demo data. Do not reset the database until backend, frontend, contracts, and every SQL file are coordinated. Deliver the complete migration in one PR so mixed contracts are never left as a permanent state. |
| ADR-75 | Local analysis supports offline preparation and a durable queue per user | 2026-11-30 | Accepted | At the express request of the user, the HU-05 allows the archived PDF, the active template and the effective configuration to be prepared online in IndexedDB to later run the local engine without a network. The shell and static resources are cached with a Service Worker; API, Auth, and Storage responses are not cached. The results are saved in an IndexedDB outbox identified by user and document, and are forwarded when the connection is recovered; When the server accepts them, the result and the local packet are deleted. That sensitive data does not have additional encryption and the UI warns to use a private computer. The offline job does not write to `jobs`; the trace of that table only represents activity reported to the server. A template that is no longer active may cause the server to reject the resubmission; in that case, the outbox is preserved. There are no schema or API contract changes. |
| ADR-76 | A retry may replace metadata and content only for a report whose PDF has not been archived | 2026-12-01 | Accepted | A failed or corrupt upload can require a repaired PDF whose hash, name, size, or page count differs. The retry endpoint updates the existing report metadata before uploading, preserving its `document_id`; it rejects a hash already owned by another live document and conditionally updates only while `file_path IS NULL`. Archived documents cannot be changed through this flow. The analysis is unchanged: the analysis UI requires an archived PDF before starting, so a pending report has no analysis to overwrite. No database migration is required; the update uses the actor JWT and existing RLS. |
| ADR-77 | The analysis risk schema is `AnalysisRiskResource`, and the block request documents `start_page` / `end_page` | 2026-12-03 | Accepted | Translating `RiesgoResource` to `RiskResource` collided with the risk-management `RiskResource` already defined in `schemas/risks.py`. FastAPI then exports both under module-prefixed names and the plain `RiskResource` disappears from the contract, which breaks the generated frontend types. The analysis risk keeps its own name, `AnalysisRiskResource`, and the risk-management schema keeps `RiskResource`. Response bodies do not change. In the same correction, `BlockRequest` declares `start_page` and `end_page` first in its `AliasChoices`: the browser and the integration tests send the snake_case names, and the camelCase forms remain accepted aliases. The generated types then describe what clients actually send. |
| ADR-78 | `odd/`, `referencias/`, and `docs/legacy/` are removed; the approved synthetic PDF moves to `docs/synthetic/` | 2026-12-03 | Accepted | The customer decided that the working records, the third-party clone, and the historical originals are temporary and add nothing to the delivered repository, so `docs/` becomes the only documentation source. The synthetic PDF is the one piece of that material the product depends on: ADR-66 limits the DeepSeek exception to it and `backend/scripts/seed_synthetic_portfolio.py` reads it by default, so it moves to `docs/synthetic/Synthetic_Vulnerability_Assessment.pdf` and the seeder default plus every reference are updated in the same change. Two consequences: the `referencias/` exclusion recorded in ADR-74 no longer applies, because no path is excluded from the English rule; and `docs/VULNERABILITY-TRACKER-REFERENCE-ANALYSIS.md` becomes the only record of the `vulnerability-tracker` prototype, since the clone is no longer in the repository. |
| ADR-79 | The interface is redesigned for non-technical management in three deliveries: information and navigation, then responsive, then density | 2026-12-03 | Accepted | The application will be used by administrative and management staff who are not technical, and the audit of the frontend showed that the screens display what the system can produce rather than what a manager has to decide: a home built from per-status counters, a panel that repeats its own button, raw JSON dumps, extracted fields without labels, raw status and role keys, and an error that asks the user to read the API logs. Recording a follow-up took seven clicks across four screens, because the finding dialog had no follow-up action and the finding had to be found again in the pentest form. **Delivery 1, information and navigation:** the home becomes the attention inbox, with the four indicators and the attention list showing the date, the countdown, the status, the owner, and the next action per item; the finding dialog gains the follow-up action, and the existing management form is not altered; the technical noise is removed from the reading surfaces; `/portfolio-summary` is retired, because its content is already embedded in the summary and no navigation element linked it; the sidebar is ordered and labeled for management. **Delivery 2, responsive:** a collapsible sidebar, breakpoints, and table overflow. **Delivery 3, density:** a larger base typography, larger controls, and more air between blocks. None of the three changes the API contract, the permissions, the palette, the 1 px border depth, the restricted radii, or the two modes. The extracted `data` fields are labeled by humanizing their key, because they are customer-defined (PP-13) and no catalog is invented for them. The name of the active organization is not shown: `ProfileResource` carries only `organization_id`, so the literal placeholder is removed and the contract change stays open as PP-28. |
| ADR-80 | The management density scale: a 16 px base typography and a 5 px spacing unit | 2026-12-03 | Accepted | Delivery 3 of ADR-79. The first delivery changed what the screens show, and the user reported that the interface still looked the same, because its density had not moved. The 14 px base and the 4 px unit were chosen so that twenty rows and four filters fit on one screen: the argument of an operator who processes rows, not of management staff who read a screen in order to decide. The base becomes 16 px and the unit becomes 5 px (`--spacing: 0.3125rem`), so `h-8` is 40 px, `p-4` is 20 px, and `gap-4` is 20 px. Density is therefore decided by one token instead of by every component, and a future change is a change of that token. The frame measures that must not move with the unit are declared in pixels: a 60 px top bar and a 260 px sidebar. The attention row becomes two columns, so the deadline and the next action are scanned without reading the finding. The palette, the 1 px border depth, the restricted radii, the two modes, the API contract, and the permissions do not change. The design verifier does not measure the scale: a change of density is a decision, not an accident, and a pixel threshold in a script would turn a documented decision into a failing build. |
| ADR-81 | Responsive behavior: the sidebar is a drawer below `lg`, the page never scrolls sideways, and a phone is for consulting and deciding | 2026-12-03 | Accepted | Delivery 2 of ADR-79. A fixed 260 px sidebar leaves 100 px of content at 360 px, so below the `lg` breakpoint the sidebar is hidden and a toggle in the top bar opens it over the content, behind the same opaque 70% veil a dialog uses; it closes when the route changes and when `Escape` is pressed, and from `lg` it is a column again. The top bar hides the user's name, the role, and the mode labels below `sm`, so it fits at 360 px. **The page never scrolls sideways:** `Panel` scrolls its own content, so a table keeps its columns and the panel keeps its title, and a long word such as a file name wraps inside a `min-w-0` container instead of pushing the screen wider. The control height of ADR-80 (40 px) is the touch target, so a phone needs no separate scale. Technical configuration (model, templates, organization, users) stays designed for a desktop and remains reachable and functional on a phone: nothing is hidden and no permission changes, because the phone is for consulting and deciding. The palette, the 1 px border depth, the restricted radii, the two modes, the API contract, and the permissions do not change. |
| ADR-82 | The analysis selector offers every active visible version, the generic system template included | 2026-12-03 | Accepted | The customer reported that the analysis screen hid the generic template as soon as the organization owned templates, so the analyst could not choose it. ADR-56 listed only the applicable group and that rule is amended: the browser lists every active visible version, because the read policy already returns the system template (`organization_id is null`) and `templates.view` is granted to every role. The organization's own active version remains the default, and the generic one is the default only when the organization has no template. When the organization owns templates and none is active, the generic version is selected and the screen says so, because ADR-52 keeps the generic template as a fallback and never a silent substitute for one the organization has defined. The backend re-resolution under RLS, the version and active checks, the organization precedence, the choice that stays inside the analysis, and the HU-10 reanalysis rule do not change. No API contract, permission, or data model change. |
| ADR-83 | The analysis response states which template produced it and when | 2026-12-03 | Accepted | The results screen has to tell a non-technical user what was analysed, and the analysis response carried only `template_version`: the template name and the timestamp were columns of `document_analyses` that no DTO exposed, so the screen could not say which template was used or when. `AnalysisResource` now adds `template_name` and `analyzed_at` (`document_analyses.created_at`), both nullable: the name is null when the template is not visible to the actor or no longer exists, and the timestamp is null when it is unknown. The name is resolved under RLS with the actor's JWT, in one batched read and never one query per analysis. `template_id`, `user_id` and `model` stay out of the response: they are internal identifiers or technical detail that a reading surface must not show. The envelope, the status codes, the pagination metadata, the permissions, the `analysis_history` comparison projection, and the reanalysis rule of HU-10 do not change. |
| ADR-84 | A template field cannot repeat a field of the analysis envelope | 2026-12-03 | Accepted | The first sample seeder declared `title` and `description` as data fields, and the analyses of those templates extracted nothing: the schema describes the `data` object of a finding inside the fixed envelope `{summary, risks[{key, title, description, data, evidence, confidence}]}`, so a repeated name asks the model for something the response already carries, the model returns an empty `data`, and the analysis silently produces no findings. The rule now lives in the domain (`validate_template_schema`): a **top-level** field named `key`, `title`, `description`, `evidence`, or `confidence` is rejected with 422 and the reason; a nested object may still declare its own `title`. It is a domain rule and not only a form check, because the guided form can be bypassed from the advanced mode of the editor and by direct API calls. The status code, the `invalid_template_schema` error code, the envelope, the permissions, and the data model do not change. The repair script inserts corrected versions directly, so the defective templates of the demo can still be repaired. |
| ADR-85 | The second recorded decision is a remediation, and the stored value is renamed to match | 2026-12-05 | Accepted | The decision vocabulary is part of the data model and of the API contract, so it cannot be renamed in the interface alone: the dropdown, the API, the export and the stored rows would then say different things for the same decision. The customer-facing term for the second decision is "Remediation", so the value is renamed end to end: the domain tuple (`RISK_DECISIONS`), the HTTP mapping, the RPC validation, the CHECK constraint of `risks.decision`, the existing rows, the dropdown options, the acceptances queue label and the exported report label. The rows are renamed and not dropped: the decision keeps its meaning, its expiry date and its history entries. The rules do not change: an accepted risk still requires a decision type and an expiry date, and the expiry applies the same way to a remediation as to an acceptance. `in_remediation` remains a status and not a decision. A decision outside the vocabulary is refused with 422 for every status, so a value the column forbids never reaches the database. |

| ADR-86 | The readiness probe reads the catalog with the querying role, and the trigger functions are not callable by an anonymous visitor | 2026-12-06 | Accepted | The Supabase advisor reported three findings on the deployed schema: an **ERROR** because `public.health` ran with the privileges of its owner (lint 0010), a WARN because `security.token_session_id()` had no `search_path` of its own (lint 0011), and a WARN because `anon` could execute two trigger functions (lint 0028). The view is recreated with `security_invoker = true`, so it enforces the permissions and the RLS policies of the querying role. The probe is a public endpoint and it never reads with the service key, because bypassing RLS would make the probe misrepresent what the server can see; for the counts to stay real, the role and permission catalogs gained a read policy for `anon`. They are system reference data with no personal data, which the interface already shows to a signed-in user. The helper that reads the session claim gets `search_path = ''` because it reads no relation. The two trigger functions lose the EXECUTE grant of `anon`: PostgreSQL does not check that privilege when a trigger fires, and nothing calls them through the Data API. The business RPCs keep their `authenticated` grant (ADR-37). |
| ADR-87 | Reusable email templates are organization-scoped, managed with `risks.manage`, with an editable body and a fixed subject | 2026-12-06 | Accepted | The base email template is generated when a report is sent, and the customer asked for reusable templates that can be created and reused. The open question (PP-27) was their scope, who manages them, and which parts are editable. **Scope:** the organization, not the person — a pentest report is read by the organization, so a template only its author can see is a message draft, not a reusable template. **Management:** the holders of `risks.manage` create, edit, activate, and deactivate the organization's templates, and every member may use an active template when sending. The permission is the one that already governs sending the report, so no second permission is introduced. **Editable parts:** the body; the subject belongs to the base template and stays fixed, because it identifies the report type to the recipient and is part of the base contract of the email. The data model, the API contract, the envelope, the permissions of the other features, and the base template do not change: this ADR documents the scope and the permissions that the checklist gate 13.5 requires, and the management interface remains a separate delivery. The decision was taken without an answer from the customer during the closing of the verification gates, so it is recorded as the recommended option and is amended if the customer decides otherwise. |


| ADR-89 | The grouped metric of the workspace is drawn by Chart.js, with square corners, no animation, and every value published as text | 2026-12-07 | Accepted | The grouped widget was bars drawn with the components of the design system, and it read as a list of numbers with a decoration: the reader had to compare the lengths by eye to see which group carries the risk. A dashboard that only informs is not a dashboard, and the customer asked for a chart library that the user can configure dynamically. **Chart.js 4.6.3** with the Vue binding `vue-chartjs` 5.3.7 draws it: it is the smallest library that covers the two shapes the workspace needs (a number and a horizontal bar chart), it renders from a plain data object, so the chart of a widget is built from the widget itself, and it is configurable enough to obey the design system. The chart obeys it: **square corners** (`borderRadius: 0`), **no animation** (a bar that grows is decoration, not information), the palette of the current mode read from the CSS variables, and a 1 px line for the grid. **Every value is published as text**: the tooltip carries the exact count, and a table that only a screen reader sees carries every group with its count, because a canvas is not read by a screen reader and the number must never be carried by the bar alone. The dependency is pinned in the lock file and recorded in section 1.0. The cost is measured: the library lands in the **lazy chunk of the home route** (175.80 kB raw, 61.45 kB gzipped, of which Chart.js is about half), so it is not part of the bundle that every screen downloads. The decision the customer had left open (Annex A of the proposal: whether the grouped metric uses a chart library) is closed by the customer on 2026-12-07 |
| ADR-90 | The home's workspace becomes a generic report template: a grid of widgets with swappable chart types, per-widget customization and analytic interaction | 2026-12-07 | Accepted | The customer asked for the Freshservice Analytics look: a reusable report template with a modular grid of widgets, interchangeable chart types, the customization of the look, and filters, drill-down and the underlying data. **It amends ADR-88 and ADR-89.** **The template is generic.** `AnalyticsTemplate` receives the widget configuration and the data source by props, so it serves the risk metrics today and any other module tomorrow; the risks are one consumer of it, not the template itself. **The model of a widget** has three parts: the **data** (the metric, the dimension, the scope, the period, the threshold, the service), the **visual** (the chart type, the palette, the title, the style overrides), and the **interaction** (the filters, the sort, the drill-down). The **chart types** are eight: the KPI card, the vertical bar, the horizontal bar, the stacked bar, the donut, the line, the heatmap and the summary table; the type is a property of the widget and the data behind it does not change when it changes. The **palettes** are three: one color for the bars and the KPI, a color per category, and a sequential scale for the heatmap. The **customization of the look** is an override, not a second design system: the background, the opacity, the border (its color, its width and its sides), the title (its text, its color, its visibility) and the radius of the **plot area**; the widget frame keeps the square corners of section 3.2 of the design document, because a card that contains information has square corners there, and a non-zero radius on the frame is a change of that decision that the customer still owns. Every value is published as text, as ADR-89 states. The **interaction** is analytic: the filters apply to the widget or to the report, a click on a segment filters the widget that was clicked, and the underlying data is a bounded table of the rows behind the number. The filters are a fixed enumeration of fields (status, owner, service, version) applied by the database function as parameters, never as interpolated text. The decisions the customer still owns are registered as PP-38 to PP-42. **The canvas follows the viewport** — four columns on a wide screen, two on a tablet, one on a phone — and a widget wider than the columns of the viewport takes the whole row, so no chart is squeezed and the screen never scrolls sideways; the guide of the studio is drawn with the cells of the same grid, so it can never be taller than the canvas nor cover the block that follows it. **The inspector is a panel the user opens and closes**: the studio opens with the canvas at its full width, the panel opens when a widget is selected or from the toolbar, it carries a visible way out, it is a fixed column of 340 px beside the canvas on a wide screen, and it is a full-width panel under the canvas on a narrow one. **The measured cost:** the catalog of eight types, the canvas, the inspector and the toolbar land in the lazy chunk of the home route, which is 254.62 kB raw and 86.21 kB gzipped after this decision (it was 175.80 kB raw and 61.45 kB gzipped with the single chart of ADR-89); no other route downloads them |
| ADR-91 | The home shows a generic board with every chart type by default, and a layout accepts twelve widgets | 2026-12-07 | Accepted | The customer asked that the board a user sees on entering the home already shows the different chart types, so each person starts from a complete generic board and personalizes it. **It amends ADR-88 and ADR-90.** The default board keeps the four indicators of ADR-79 as its first row and adds one widget of every other chart type of the catalog — the column, the horizontal bar, the stacked column, the donut, the line, the heatmap and the summary table — each with the metric and the grouping that fits it: the open findings by status, by service, by age and by version, the overdue findings by service, the pending follow-ups by owner, and the closed findings by service. **A layout accepts twelve widgets** instead of eight: the board needs eleven, and the user needs room to add one. The buckets of the `age` dimension are a fixed sequence and the alphabet is not that sequence, so a label sort of that dimension orders the buckets by age and a line over the ages reads from the youngest to the oldest. The board stays generic: every widget answers something that matters to anybody who uses the platform, and the attention list stays below it. A user who configures nothing sees the board; a user who configures keeps their own |
| ADR-92 | The default board opens with an area chart over the whole width and two charts at half the width, and the catalog gains the area type | 2026-12-07 | Accepted | The customer showed an analytics home whose first block is one chart over the whole width of the container with two cards at half the width below it, and asked that the generic board of the home opens with that shape, so it is the first thing a person sees on entering. **It amends ADR-90 and ADR-91.** The catalog of chart types gains **area**: a line whose surface is filled with the subtle blue of the mode, a solid token of the ramp and never a translucent color, so it obeys the design system of ADR-38; the type is a property of the widget like the others, and the inspector offers it with its own icon. The default board is now: the open findings by age as an **area over the whole width of the canvas** (four columns, two rows), the open findings by status and by service at **half the width** each, then the four indicators of ADR-79 as numbers, and one widget of every other chart type — the stacked column, the donut, the line, the heatmap and the summary table. The rule of ADR-91 that the board shows every chart type of the catalog stays: the line now answers a different question, how old the closed work is, so no widget repeats the data of another. The board holds the twelve widgets a layout accepts, so the studio cannot duplicate a widget until one is removed. The attention list stays below the board. The cost is measured: the lazy chunk of the home route is 254.62 kB raw and 86.21 kB gzipped after this decision, the difference with the figure of ADR-90 being the filler of Chart.js that draws the surface of the area |
| ADR-93 | The drill-down opens the rows of the group that was pressed, and the underlying data shows no internal identifier | 2026-12-07 | Accepted | The customer reported two defects of the underlying data of a widget: the table showed the key of the finding — an identifier of the application, not information the reader came for — and pressing one group of a chart listed every finding the widget counts, while pressing a second group of the same widget closed the list. **It amends ADR-90.** The rows endpoint takes the **group** the user pressed, and `public.risk_metric_rows` (migration 047) keeps only the rows whose group is that one, computed with the same expression `public.risk_metrics` uses to build its buckets, so a row always belongs to the group the chart shows; the dimension and the group are values of the query, never a fragment of SQL. A group only exists when the widget groups its findings, and the buckets of `age` are a fixed sequence, so a group the dimension cannot produce is rejected by the domain before it reaches the database. Pressing the same group again closes the list; pressing another group opens that one. The table of the underlying data shows the title, the status, the owner, the target date, the service and the score, and no longer the key of the finding. The drill-down stays conservative: it never filters the whole report (PP-39) |
| ADR-88 | The indicators of the home become a workspace of widgets that the user arranges, and the attention list is not replaced | 2026-12-07 | Accepted | **It amends ADR-79.** The home answers one question — what requires a decision now — and its indicators are the same four for everybody, so a lead with twelve services leaves the home and filters by hand to answer a question about their own scope. The indicator block becomes a workspace: each widget has a metric, a dimension, a scope, a period, and a threshold, and the user arranges the widgets of their home. **The default layout is the four indicators of ADR-79 and two generic groupings (the open findings by status, and the open findings by service), and the attention list stays below it:** the inbox is not replaced, it is still the first thing the home answers. The default is generic in the sense of the generic system template: every widget of it answers something that matters to anybody who uses the platform, so it works for an organization that never configured anything. **The workspace is an addition to the home, never a requirement:** when it cannot be loaded, the home reads the four indicators from the summary and the screen is never blank. The counts happen in the database, in `public.risk_metrics`, so the API never receives the rows it counts; the answer is bounded to twenty buckets and carries the total and the flag of a truncated answer. The metric rules are the rules of the summary (`app/domain/services/risk_rules.py`) translated into SQL, and the integration test `backend/tests/integration/test_dashboard_metrics.py` pins that the home and the summary screen never disagree. The layout is kept per user in `public.dashboard_layouts`, isolated by the row level security: a user reads and writes their own layout, an administrator reads the layouts of the organization, and the payload is validated before it is persisted. The permission is `documents.view`, the same one the summary requires. No chart library is added: a grouped widget shows a bar and the count of every group, and the count is always visible, because the bar is an aid and never the value. The decisions the customer still owns — the scope of the widgets, the dimensions, the periods, the export, the sharing, and the retention — are recorded as PP-31 to PP-37. The API contract adds `POST /api/v1/dashboard/metrics`, `GET` and `PUT /api/v1/dashboard/layout`, and `POST /api/v1/dashboard/layout/reset`; nothing else changes |

| ADR-96 | Expose the effective organization name in the session profile | 2026-12-08 | Accepted | `GET /api/v1/auth/me` adds nullable `organization_name` so the shell can identify the active organization. The lookup runs only for that endpoint with the actor JWT and existing organization row-level security, using the already resolved `organization_id`. It returns null when no visible row exists; membership selection, roles, permissions, and the user-administration profile response are unchanged. |
| ADR-99 | Require document read permission on the Documents routes | 2026-12-08 | Accepted | The list and detail routes reuse the existing navigation guard: a signed-in user without `documents.view` goes to Home rather than opening a page that cannot load. This is a navigation rule; the backend remains the authorization boundary. |
| ADR-98 | Scope administrative profile updates to the active organization | 2026-12-08 | Accepted | Migration 049 adds the existing membership predicate to both `USING` and `WITH CHECK` for the `users.manage` branch. Self updates, the privilege-column trigger, role grants, the read policy, and existing public responses remain unchanged. This makes the write boundary explicit rather than relying on row visibility. Closes PP-17 without deciding PP-18. |
| ADR-97 | Share the page-range contract through golden cases | 2026-12-08 | Accepted | Keep separate Python and TypeScript implementations with a shared fixture for inclusive, one-based page ranges on valid integer inputs. The function is small and pure; code generation and dual package publishing would add build and release dependencies without improving the current contract. Test behavior changes in both languages against a shared case. Validation errors and browser text processing remain local concerns. Closes PP-14. |
| ADR-94 | The DeepSeek proxy returns why a completion ended, and the browser adapter reports a truncated answer the way the local engine does | 2026-12-08 | Accepted | An analysis on the cloud test model failed with `Invalid JSON from DeepSeek (characters=6667)` after two retries. The answer was not invalid: it was **cut by the output limit** of the Map step (1536 tokens, about that many characters), and the client could not tell, because the proxy returned only the content and dropped the metadata of the completion. The pipeline already knows what to do with a truncated answer — it splits the block and infers again with less text — but it recognizes it by the message of the local engine (`Invalid JSON (finish_reason=length; ...)`), so with DeepSeek it retried the same truncated request three times and failed. **It amends ADR-63 and ADR-66.** The proxy now answers with `content`, `finish_reason` and `completion_tokens`; the last two are metadata of the call and carry no document text, so the privacy rule is untouched. The adapter removes a code fence before parsing and, when the JSON is invalid, reports the reason the provider sent with the same shape the local engine uses, so both engines take the same path. The error never includes the model output. The envelope, the status codes and the pagination metadata do not change; the OpenAPI contract and the frontend types are regenerated in the same commit |

| ADR-95 | Named risk views are private, typed filter preferences rather than saved finding results | 2026-12-08 | Accepted | The grouped `/risks` screen needs to restore only report search, finding search, and finding status across sessions. A dedicated owner-and-organization relation with typed columns keeps the preferences separate from findings and disallows arbitrary payloads. The use case validates `documents.view` and current membership; RLS independently enforces the same scope using the request JWT. A create allocates a new ID, and only an explicit update addressed to that ID replaces its contents. The existing portfolio, findings, Home, and authorization contracts are unchanged. |

### 10.1 Recording a New Decision

1. Assign the next ADR-NN.
2. Record the decision, date, status, and rationale in the table.
3. If the decision changes the folder structure, data model, or API contract, update the
   corresponding section of this document **in the same commit**.
4. If it closes an open question, mark it in `PENDING-DECISIONS.md`.

---

## 11. References

- Product context: [PRODUCT-CONTEXT.md](PRODUCT-CONTEXT.md)
- Open questions: [PENDING-DECISIONS.md](PENDING-DECISIONS.md)
- Method and code contracts: [../SKILL.md](../SKILL.md)
- Verification gates: [../CHECKLIST.md](../CHECKLIST.md)
