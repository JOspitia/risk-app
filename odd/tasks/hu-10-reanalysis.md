# HU-10 — Reanalysis with the Current Template

Feature implementation notes for `docs/HU/HU-10-REANALYSIS-WITH-CURRENT-TEMPLATE.md`.
Implemented in temporary worktree `C:/Users/Johan/AppData/Local/Temp/opencode/risk-app-hu10`,
branch `feat/hu-10-reanalisis`, based on `main` (0b9caf6). The repository root remains untouched:
HU-09 is being worked on there.

---

## Specs

Specs quote source text. `S#` denotes a work unit; each references
acceptance criteria (CA), error paths (SP), and edge cases (EC) from
`docs/HU/HU-10-REANALYSIS-WITH-CURRENT-TEMPLATE.md`.

### S1 — Scope and location

- User request (translated): “Could you work on HU-10 in the temporary project? I’m working on HU-09 in the root folder. Start from main; if anything HU-10 needs from HU-09 is blocking, don’t implement it—validate it against the root project, where HU-09 is being worked on.”
- Build HU-10 **from `main`** in a separate worktree.
- Anything HU-10 needs from HU-09 that is absent from `main` **is not reimplemented**: validate it against the root (where HU-09 is in progress) and document the integration point.

### S2 — Reanalysis does not request the file (CA-01)

> “Reanalysis does not ask the user for the file: the frontend retrieves the PDF from the private bucket using a signed URL, and the PDF **never** passes through the backend function.”

- The PDF travels from the private bucket to the browser. The backend **never** receives the file.
- The UI does not open the file picker in reanalysis mode.

### S3 — The previous analysis is retained (CA-02, CA-11)

> “The previous analysis remains queryable and is not overwritten.”

> “Reanalysis persistence is atomic: the previous analysis moves to history, the new one becomes current, and the document is marked `completado`, **in one transaction**.”

- The transaction already exists in `guardar_analisis` (migration 021): it moves the current analysis to
  `analisis_historial` and updates `analisis_documentos` in the same operation.
- HU-10 does not rewrite that RPC: it reuses it and adds the **reanalysis state** (a new job of type `reanalisis`).

### S4 — Reanalysis is an additional job (CA-03)

> “An in-progress reanalysis has `tipo = 'reanalisis'`, its own progress and activity log, and the previous job is not modified.”

- The new job is opened with `tipo = 'reanalisis'`.
- The previous job (for the original analysis) is not modified.

### S5 — Offer only when the template has changed (CA-04)

> “Given a document whose analysis used the current template version, when its details are opened, the reanalysis action is not offered.”

- If the template version used by the original analysis matches the active version, reanalysis is unavailable: the action is not offered and the backend returns 409.

### S6 — Record the template version (CA-05, CA-10)

> “Given a reanalysis using template version 2, when the analysis is queried, the response contains `plantilla_version = 2`.”

> “Reanalysis uses the current template: the pipeline uses the schema and instruction from version 2.”

- Reanalysis uses **the organization’s active template** at request time, not the template from the original analysis.

### S7 — A failure does not leave the document without an analysis (CA-06)

> “Given a reanalysis that fails partway through, when the job ends in `error`, the previous analysis remains current and queryable.”

### S8 — Warn when fewer findings are detected (CA-07)

> “Given a previous analysis with 5 required fields detected, when reanalysis detects 3, the response says fewer fields were detected than in the previous analysis, and the new result is still saved.”

- The warning is **informational**: it does not block or roll back the operation.

### S9 — Compare by risk (CA-12, first occurrence)

> “Given a reanalyzed document with risks `r-a`, `r-b`, and `r-c`, while the previous analysis had `r-a`, `r-b`, and `r-d`, when comparison is requested, the response says `r-a` and `r-b` **persist**, `r-c` is **new**, and `r-d` **disappeared**; if the templates differ, the response warns about it.”

### S10 — Do not match keys across different documents (CA-13)

> “Given two documents analyzed with the same model and template, when their risks are compared, they are **not** matched by `clave`, because the key is opaque and meaningful only within the analysis that produced it.”

### S11 — Error paths and status codes

| Case | Behavior | Code |
|---|---|---|
| SP-01 | The document is **not archived**: 409. Reanalysis requires the file; the message says to upload it again | 409 |
| SP-02 | The **template has not changed** since the original analysis: 409. Nothing needs updating | 409 |
| SP-03 | The document is **being processed**: 409. A document already under analysis cannot be reanalyzed | 409 |
| SP-07 | The **active template was deleted**: 404. No current template is available for reanalysis | 404 |
| SP-09 | The user **lacks `documentos.analizar`**: 403 | 403 |
| SP-10 | The document belongs to **another user**: 404 across organizations; 403 within the same organization if permission is missing | 404 / 403 |
| SP-12 | The **new result fails validation**: 422 and nothing is persisted. The previous analysis remains current | 422 |

- Check `documentos.analizar` **in the use case**, not only in the router
  (CA-09).

### S12 — Reanalysis does not create a new document (CA-12, second occurrence)

> “Given an archived document, when it is reanalyzed, it remains **the same**
> `documento_id`, and the file hash does not change.”

> Note: the HU numbers two criteria as CA-12. The second becomes **CA-14**, and the HU is corrected
> in the same commit.

### S13 — Endpoints (API contract)

- `POST /api/v1/documentos/{id}/reanalisis` -> opens the reanalysis job and returns
  `trabajo_id`. This endpoint is already documented in section 7 of `docs/ARCHITECTURE.md` (endpoint
  table).
- `GET /api/v1/documentos/{id}/reanalisis` -> reanalysis **status**: whether it can run, which
  template version was used, and which version is current. It is read-only and lets
  the UI decide **whether to offer the action** (CA-04) without depending on HU-09's results
  HU-09.
- Both response envelopes and status codes follow the `SKILL.md` contract (contract 1.9).

### S14 — What is NOT implemented (explicit assumptions)

| Parameter | Value | Reason |
|---|---|---|
| `permitir_reanalisis` | `true`, no switch | `[PROPOSED]` in the user story. PP-10 remains open: the client decides |
| `max_reanalisis_por_dia` | no limit | `[PENDING]` in the HU and PP-09: depends on actual usage |
| `version_maxima_analisis` | no limit | `[PROPOSED]` in the HU |
| Compare different **documents** | not allowed | CA-13: the key is opaque |

- SP-11 (429 for exceeding a limit) **does not apply** until the client defines the limit. Document
  it; do not simulate it.
- CE-03 (500 reanalysis requests in a loop) is bounded by the same assumption.

### S15 — Comparison: defining “a detected required field”

The HU does not define the count, and PP-13 remains open (the client defines the specific fields).
Explicit assumption, to be confirmed with the client:

> **Detected fields** in an analysis = the number of distinct keys in `datos` (the fields
> defined by the template) that have a non-`null` value in at least one risk in the
> analysis.

- This is countable, explainable, and testable with the current generic template.
- If the new count is **lower** than the previous one, the response warns: “reanalysis detected N
  fewer fields than the previous analysis.”

---

## Tasks

| ID | Spec | Task | Path | Commit |
|---|---|---|---|---|
| T1 | S3, S4, S6, S11 | Migration `027_reanalysis.sql`: RPC `abrir_reanalisis` (archived document, in `completado`, different active template, job `tipo = 'reanalisis'`) | backend writer | `f5a39dc` |
| T2 | S8, S9, S10, S15 | Domain and application: pure analysis comparison (detected, persistent, new, and disappeared fields; warning for different templates) and use cases | backend writer | `f5a39dc`, `5853b7d`, `62646cf` |
| T3 | S5, S11, S13 | HTTP: `POST` and `GET /api/v1/documentos/{id}/reanalisis`, schemas, resources, and permissions | backend writer | `5853b7d`, `7849d3b` |
| T4 | S2..S12 | Backend tests for acceptance criteria and error paths | backend writer | `62646cf`, `c919026` |
| T5 | S2, S6, S7, S8 | Frontend: reanalysis service (signed download -> PDF in memory -> pipeline) and reanalysis mode in the analysis view | frontend writer | `05b77bb` |
| T6 | S5, S9, S12 | Frontend: reanalysis action in the detail view, comparison warning, and its test | frontend writer | `05b77bb`, `6a453e8` |
| T7 | S1, S13, S14 | Documentation: ADR, pending decisions, CHECKLIST, correction of duplicate CA, ARCHITECTURE, and OpenAPI contract | inline (parent) | `7cd85a6`, `8d9d507` |
| T8 | S1..S15 | Full verification: pytest, ruff, mypy, lint-imports, and frontend test/typecheck/build | inline (parent) | this commit |

---

## Log

- **L1** (user request, translated): “Could you work on HU-10 in the temporary project? I’m already working on HU-09 in the root folder. Start from main; if anything HU-10 needs from HU-09 is blocking, don’t implement it—validate it against the root project, where HU-09 is being worked on.”
- **L2** (location decision): Worktree `C:/Users/Johan/AppData/Local/Temp/opencode/risk-app-hu10`
  branched from `main` (0b9caf6) as `feat/hu-10-reanalisis`. The root remains on HU-09 branch
  `feat/hu-09-consulta-resultados` with uncommitted changes; those are not touched.
- **L3** (evidence, `main` baseline): Migration 021 already implements history: `guardar_analisis`
  moves the current analysis to `analisis_historial`, updates `analisis_documentos` in the same
  transaction, and closes the document job. HU-10 does not rewrite that RPC.
- **L4** (evidence, `main` baseline): `abrir_trabajo` (migration 022) **rejects** documents in
  `completado` and creates jobs with fixed `tipo = 'analisis'`. HU-10 therefore needs its own RPC,
  `abrir_reanalisis`.
- **L5** (evidence, root with HU-09): HU-09 already exposes `plantilla_version` in analysis details
  and rewrites `DocumentoDetalleView.vue`. HU-10 does **not** reimplement that read: it adds its own
  status endpoint (`GET /documentos/{id}/reanalisis`), and integrating it into details is the only
  part that must be reconciled when HU-09 lands.
- **L6** (decision): Risk comparison and detected-field counts are computed in the backend as pure
  code and returned in the registered-analysis response.
- **L7** (explicit assumption, S15): “Detected required fields” means distinct keys in `datos`
  with a non-`null` value in at least one risk. PP-13 remains open.
- **L8** (new ADRs, 2026-11-29): **ADR-48** — reanalysis opens its own job with
  `tipo = 'reanalisis'` and its own RPC (`abrir_reanalisis`), because `abrir_trabajo` rejects
  `completado` documents and fixes the job type to `analisis`; their preconditions are opposite.
  **ADR-49** — comparison is computed on the server as pure code, matching risks by `clave`; the key
  is opaque and meaningful only within the analysis that produced it (CA-13).
- **L9** (HU-09 overlap map, verified against root): HU-09 does **not** touch `RegistrarAnalisis`,
  `AnalisisRegistradoDTO`, or `AnalisisRegistradoResource`, so the registration response can include
  `comparacion` without conflict. The only actual overlap is `frontend/src/views/DocumentoDetalleView.vue`,
  which HU-09 rewrites entirely; the reanalysis button must be reapplied there. Each branch regenerates
  `frontend/src/api/types.ts`.
- **L10** (new ports and modules, to avoid HU-09 overwriting them): `domain/services/comparacion_analisis.py`,
  `domain/ports/reanalisis.py`, `application/dto/reanalisis.py`, `application/use_cases/reanalisis.py`,
  `adapters/supabase/reanalisis.py`, `adapters/http/schemas/reanalisis.py`, and
-  `adapters/http/routers/reanalisis.py` belong to HU-10. Its use case lives in a separate router
  with the same `/api/v1/documentos` prefix, avoiding competition with routes HU-09 adds to
  `routers/documentos.py`.
- **L11** (verification, 2026-11-29, worktree): `uv run pytest -q` -> **431 passed** (unit,
  contract, and integration tests against local stack; migration 027 applied with
  `supabase migration up --local`, without `db reset`). `uv run ruff check .` -> clean. `uv run mypy
  app` -> no issues in 120 files. `uv run lint-imports` -> all four contracts intact.
  `uv run ruff format --check .` -> 19 **pre-existing** files unformatted (none from HU-10); none
  were touched. Frontend: `npm run test` -> **231 tests in 44 files**, all green;
  `npm run typecheck`, `npm run lint`, and `npm run verificar:diseno` clean. Environment note: the
  worktree has no `.env` (gitignored), so backend tests need `SUPABASE_URL`, `SUPABASE_ANON_KEY`,
  `SUPABASE_SERVICE_ROLE_KEY`, and `SUPABASE_JWT_SECRET`; frontend tests need `VITE_SUPABASE_URL`,
  `VITE_SUPABASE_PUBLISHABLE_KEY`, and `VITE_API_BASE_URL`.
- **L11b** (gap closed by parent while pausing writer): The **SP-08** test (reanalysis fails midway)
  was missing. It was added to `tests/integration/test_reanalysis.py`: failure leaves the document
  in `error`, the previous analysis remains current, and reanalysis can be retried. CA-06 now has a
  test, not only an argument.
- **L12** (delivery size): The branch has **12 commits** (11 after rebase plus the linter `fix`) and
  about **5,020 changed lines** over `main`. This exceeds the 400-line PR slice, so the user decides
  the publication format: one 12-commit PR or a chain. Automated verification is covered; **manual
  browser verification** (end-to-end reanalysis with a real PDF) remains pending: pipeline and UI
  exist, but the complete path has not been run manually with the local engine.
- **L13** (two fixes by parent while pausing writer): `ConsultarEstadoReanalisis` and
  `CompararAnalisisDocumento` did not require permission; they now require `documentos.analizar`
  (deny by default, checked in the use case). Columns for the new tables were moved to shared
  module `adapters/supabase/columnas.py` (CHECKLIST Gate 4.2).
- **L14** (main advanced, 2026-11-29): **HU-09 was merged** (`ad584c1`, PR #41) while HU-10 was in
  progress. The branch was based on `0b9caf6`, 11 commits behind current `main`.
- **L15** (rebase, 2026-11-29): The branch was rebased onto `main@ad584c1`. **Two real conflicts**
  were resolved manually:
  - `backend/tests/contract/openapi.json` and `frontend/src/api/types.ts` are **generated** and must not be
    resolved manually; regenerate them (`ACTUALIZAR_CONTRATO=1 uv run pytest tests/contract` and
    `npm run api:types`).
  - `frontend/src/views/DocumentoDetalleView.vue`: HU-09 rewrote it entirely (872 lines). HU-09’s
    version was retained, then the reanalysis action was reapplied: status query,
    `puedeReanalizar` (API status **and** permission), and button. HU-09 had also created the test
    file; its version was retained and HU-10 tests were added.
  - `deps.py`, `schemas/documentos.py`, and `use_cases/documentos.py` **auto-merged** without
    conflict: HU-09 does not touch `RegistrarAnalisis` or its resource.
  - After rebase: **448 backend tests** and **257 frontend tests** (45 files) passed; `ruff`,
    `mypy`, `lint-imports`, `typecheck`, `lint`, and design verification were clean. A `fix`
    (`ba439b1`) corrected one line over 100 characters.
- **L16** (still pending): **Manual browser verification** of end-to-end reanalysis with a real PDF
  and the local engine. Automation is complete; the manual path has not been run. The branch is
  still **unpushed**: push and PR are the user’s responsibility.
