# AGENTS.md — Risk-app

Private document analysis platform: ETL, structured extraction with a local LLM, and persistence in Supabase for approximately 200 users with roles and organization-level isolation.

---

## 1. Working in this repository

### 1.1 Required reading order

Before writing or changing code:

1. `docs/PRODUCT-CONTEXT.md` — what the product does and why.
2. `docs/ARCHITECTURE.md` — stack, architecture style, folder structure, and data model.
3. `docs/PENDING-DECISIONS.md` — unresolved decisions and current assumptions.
4. `SKILL.md` — code contracts. It is normative, not optional reference material.
5. `docs/FRONTEND-ARCHITECTURE.md` — **when changing the frontend**: design system, components, and prohibited patterns. It is normative for browser UI.
6. `docs/HU/` — the user story for the feature being changed. It defines the happy path, error paths, and acceptance criteria that become tests.
7. `CHECKLIST.md` — verification gates. Every `[x]` must have evidence next to it; a checked box without evidence does not count.

### 1.2 Missing information

- Any functional behavior not defined in `docs/PRODUCT-CONTEXT.md` or `docs/ARCHITECTURE.md` is marked `[OPEN]` and recorded in `docs/PENDING-DECISIONS.md`.
- The four markers have distinct meanings and are not interchangeable:

  | Marker | Meaning |
  |---|---|
  | `[DECIDED]` | Decided and documented. It is a project fact. |
  | `[PROPOSED]` | Proposed, but not yet confirmed by the customer. |
  | `[OPEN]` | No decision exists, and one is required to proceed. |
  | `[PENDING]` | The decision is known, but a value only the customer can provide is missing. |

- **Never invent data.** Do not assume competitors, regulations, features, business fields, or people that are not named. Mark an unknown risk field `[PENDING]` in the template instead of filling it with a plausible example.
- If an assumption must be implemented to make progress, record it explicitly as an assumption in the ADR and `docs/PENDING-DECISIONS.md`; never present it as fact.

### 1.3 Decisions

- Record every decision that changes folder structure, the data model, or the API contract as an **ADR** in section 10 of `docs/ARCHITECTURE.md`, including its date and rationale.
- Closing an open question requires updating both `PENDING-DECISIONS.md` and the ADR in the same commit.

### 1.4 Commits and pull requests

- Use **Conventional Commits** with English descriptions: `<type>(<scope>): <description>`. See `CONTRIBUTING.md` for the complete guide.
- One commit, one objective. If the message needs “and,” split it into two commits.
- Only changes that pass the `CHECKLIST.md` gates may reach `main`. Work on a branch and integrate through a pull request.
- Every commit implementing an ADR or user story must reference it in the commit footer.

### 1.5 User stories guide; the checklist verifies

This question comes up often when resuming work, so the answer belongs here. The full workflow, branch naming convention, and PR-closing details are in section 15 of `SKILL.md`.

**User stories guide the work.** They are the unit of delivery. Each describes user behavior, its happy path, error paths, and acceptance criteria. Implement **one user story**, not “one gate.”

**The checklist verifies the work.** A gate is not implemented; it is a condition the code either satisfies or does not. Check `[x]` only when the supporting code exists and is verified, with evidence beside it.

The four-step cycle:

```
1. Choose the next user story from the dependency graph in docs/HU/INDEX.md
2. Implement its behavior and tests
3. Verify the checklist items touched by that story and mark them [x] with evidence
4. The story is done when its acceptance criteria pass
```

Step 3 connects the two: closing a story activates its checklist items. Gate 2 is therefore completed across six stories (HU-01, HU-02, HU-03, HU-06, HU-07, HU-09), not as a separate implementation task. The item-by-item mapping is in the “Gates by user story” section of `CHECKLIST.md`.

### 1.6 Branch naming

The branch includes the user-story number because the branch is the deliverable and the story is what gets closed:

```
feat/hu-01-session
feat/hu-06-document-upload
```

Work that does not close a user story (migration, skeleton, contracts) is named after the work block, for example `feat/schema-rls-migration`.

Backend and frontend work for one story belong on the **same branch**. Close the story together, with its acceptance criteria passing and its checklist items checked.

---

## 2. Non-negotiable rules

### 2.1 Privacy

- The original document and its text must not leave the project-controlled server or the user’s browser. Never send real content to OpenAI, Anthropic, Gemini, or another third-party API.
- In v1, ETL and the LLM run in the browser. The file is archived in private Supabase Storage so it can be retrieved later, not because the server needs it for analysis.
- Verify this rule in the **output adapter**, not in the use case: the domain does not know where a call is sent.
- Archive the PDF in private storage. Delete it when the document is deleted, not when the pipeline finishes.
- Logs, traces, and metrics must never contain document text.

### 2.2 Data isolation

- Enable RLS on every table containing user data.
- The backend must not use `service_role` for end-user requests. The only exception is the narrowly scoped and documented user-administration adapter.
- Verify organization membership in the use case, not only in the policy.
- Check permissions in the use case. Deny any missing permission.

### 2.3 API contract

- Use one response envelope, the status codes in `SKILL.md`, and pagination metadata.
- Changing any of these three is an ADR.

### 2.4 Language

- All project-maintained content must be written in English: source code, identifiers, comments, documentation, commit messages, UI text, API contracts, machine-readable error codes, and user-facing responses.
- English is the only permitted language for newly written or modified content. Do not add Spanish prose, UI text, comments, examples, filenames, identifiers, or compatibility aliases. When Spanish legacy content is found, translate or migrate it to English instead of adding a second Spanish/English representation.
- Treat this as a non-negotiable invariant: if a change introduces Spanish content or fails an English-language check, fix it before considering the work complete.
- This applies to all project documentation, including product specifications, user stories, architecture records, guides, checklists, historical documents, and task notes. Translate existing Spanish content; do not maintain language-based exceptions.
- The only excluded path is `referencias/`, which contains temporary third-party material scheduled for deletion. Do not translate or otherwise modify that directory.
- When changing technical names or contracts, update the corresponding documentation in English in the same work unit. Do not leave mixed-language adapters, view models, or documentation.
- Database table and column names use `snake_case`; endpoint names follow the conventions of their layer. Translate machine-readable error codes as part of the English contract migration, and update all consumers and tests together.

### 2.5 Clear naming

- Spell out prose: use “database,” not “DB”; use “please,” not “pls.” Code names may be short when they remain clear.

---

## 3. Code conventions

Detailed rules are in `SKILL.md`. The non-negotiable summary:

| Topic | Rule |
|---|---|
| Domain | `domain/` imports nothing from `adapters/`, `application/`, or frameworks. |
| Use cases | They do not know HTTP. Return DTOs, not raw entities. |
| Errors | Domain errors carry their own HTTP semantics. Never re-wrap them as generic errors. |
| Queries | Always parameterize queries. Source columns from a shared constant. |
| Transactions | The use case opens the transaction. One transaction, one commit. |
| Secrets | Use environment variables. Startup fails if a required variable is missing. |
| Validation | Validate LLM output against a schema before persistence. |
| Tests | An endpoint is not done until a test fails when the endpoint is wrong. |

---

## 4. Folder structure

The complete tree is in section 3 of `docs/ARCHITECTURE.md`. Summary:

```
backend/app/
  domain/        entities, value objects, ports, pure rules, errors
  application/   use cases, DTOs, audit, unit of work
  adapters/      http/ supabase/ llm/ etl/ storage/ queue/
  worker/        queue consumer
frontend/src/
  api/ stores/ views/ components/ workers/ shared/
```

---

## 5. Commands

Exact commands. The complete startup guide is in [`docs/STARTUP.md`](docs/STARTUP.md).

```
# Backend (from backend/)
uv sync                # install dependencies
uv run pytest          # full suite
uv run pytest -m unit  # unit tests only, no database
uv run ruff check .    # lint
uv run ruff format .   # format
uv run mypy app        # types
uv run lint-imports    # hexagonal boundary contracts

# Migrations (from repository root)
supabase db reset      # apply migrations to the local database (ADR-32)
supabase db push       # apply migrations to the Supabase project

# Frontend (from frontend/)
npm install --legacy-peer-deps  # see docs/STARTUP.md: openapi-typescript requires TS 5
npm run dev            # development server
npm run typecheck      # vue-tsc for .vue files
npm run build          # typecheck + design verification + production build
npm run test           # frontend tests
npm run lint           # eslint
npm run verificar:diseno  # rules from docs/FRONTEND-ARCHITECTURE.md (runs in build)
npm run api:types      # regenerate types from backend OpenAPI
```

> A build that compiles only production sources is not test validation. A build that excludes tests can succeed while tests are broken.

> **`lint-imports` is mandatory.** It verifies the hexagonal invariant: `domain/` imports nothing from `application/`, `adapters/`, or frameworks. A violation breaks continuous integration before it breaks review.

---

## 6. Stack versions

**Exact pins.** The complete table is in section 1.0 of [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) (ADR-27). Quick reference:

| Component | Version | Verified |
|---|---|---|
| Python | 3.14.10 | 2026-11-27 |
| FastAPI | 0.165.0 | 2026-11-27 |
| Python Supabase SDK | 2.34.1 | 2026-11-27 |
| Vue | 3.5.46 | 2026-11-27 |
| Vite | 8.4.0 | 2026-11-27 |
| TypeScript | 6.0.3 | 2026-11-27 |
| vue-tsc | 3.3.14 | 2026-11-27 |
| Node.js | 24 or 26 (LTS) | 2026-11-27 |
| @supabase/supabase-js | 2.119.2 | 2026-11-27 |
| @mlc-ai/web-llm | 0.2.89 | 2026-11-27 |
| Supabase CLI | 3.4.0 | 2026-11-27 |
| PostgreSQL | 17 (via Supabase) | 2026-11-27 |

> **Python 3.14, not 3.15; TypeScript 6, not 7.** These versions are not inherently bad; Vercel Functions does not offer Python 3.15 and TypeScript 7 does not expose the API required by `vue-tsc`. Pins follow the real deployment environment. See sections 1.0.1 and 1.0.2 of `ARCHITECTURE.md` (ADR-28).

When resuming work, verify whether any pinned version has changed against official registries (PyPI, npm, nodejs.org). Record a version change as an ADR before updating code. The table in section 1.0 of `ARCHITECTURE.md` is the source of truth; update both in the same commit.

### 6.1 Current decisions that require an ADR to change

| Decision | Practical consequence |
|---|---|
| Hexagonal core | `domain/` imports nothing from `adapters/` or frameworks. |
| Authentication: Supabase Auth | No custom token-issuance endpoint, password hashing, or sessions table. |
| Granular roles and permissions | The matrix lives in data (`permissions`, `role_permissions`). Check permissions in the use case, never only in the router. |
| In-app user administration | Only one adapter may use `service_role`. Everything else forwards the user JWT and lets RLS filter. |
| Browser-based LLM (v1) | ETL and LLM pipeline live in the frontend; the API persists validated results only. |
| Client-side analysis queue | The Web Worker runs the pipeline and the server tracks state in `jobs`. There is no server queue. |
| No hosted mode in v1 | The LLM runs in the browser. V1 needs no GPU server, worker, or model server. |
| Tracking in `jobs` | One model for both modes: monotonic progress, current step, and duration calculated by the server. |
| HTTP data access (PostgREST/RPC) | No TCP connection to Postgres in the runtime path. PostgreSQL functions provide atomicity. |
| Files in Supabase Storage | Private bucket, direct browser upload, one-hour signed URL. Vercel cannot persist files or accept a 30 MB PDF. |
| Default retention | Keep until the owner or an admin deletes it. No automatic expiration. This is an assumption, not final policy. |
| Interchangeable providers | LLM engine, storage, and deployment are ports. A provider change is a new adapter, not a new project. A hosted engine requires an ADR. |
| Tiered deployment | Vercel (frontend + API), Supabase (data and files), Docker (local). |
| Derived chunk size | Calculate it from the model context window; never hard-code it. |

---

## 7. Repository map

| Path | Purpose |
|---|---|
| `docs/PRODUCT-CONTEXT.md` | Product: what it does, for whom, and under which constraints. |
| `docs/ARCHITECTURE.md` | Stack, architecture, folders, data model, and ADRs. |
| `docs/FRONTEND-ARCHITECTURE.md` | Frontend design system: palette, typography, components, screen map, and prohibited patterns. |
| `docs/ANALYSIS-RESULT-CONTRACT.md` | Risk result shape: our wrapper and template content. |
| `docs/PENDING-DECISIONS.md` | Open questions, impacts, and assumptions. |
| `docs/HU/` | User stories: happy path, error paths, and acceptance criteria. |
| `docs/STARTUP.md` | Local startup: requirements, commands, and workflow. |
| `SKILL.md` | Method and code contracts (installable skill). |
| `CHECKLIST.md` | Verification gates (19); checked items include evidence. |
| `CONTRIBUTING.md` | Commit and pull-request conventions. |
| `backend/` | FastAPI API: `app/`, `tests/`, `api/`. |
| `frontend/` | Vue 3.5 SPA: `src/`, `workers/`. |
| `supabase/` | `config.toml` and `migrations/*.sql`: project schema. |
| `shared/` | Shared Python/TypeScript fixtures (chunking golden cases). |
| `referencias/` | Temporary third-party clone; read-only and scheduled for deletion. |
| `docs/legacy/` | Historical source documents included in the English documentation migration. |
