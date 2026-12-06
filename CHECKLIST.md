# Verification Checklist — Risk-app

> Gates run **against a running server**, not mocks. Each item represents a failure that
> has occurred in another project. An unverified item does not count as complete.

- **Status:** Current
- **Last updated:** 2026-12-02

---

## How to read the checkboxes

| Mark | Meaning |
|---|---|
| `[x]` | **Verified with evidence.** Evidence appears on the same line or in a comment |
| `[ ]` | Pending |
| `[~]` | **Partial.** Some requirements are met and others are not; the gap is stated |
| `[-]` | **Deferred.** Not applicable in this phase; the reason and location are documented |

A checked box without evidence **does not count as complete**: it is a promise, not
verification. That is why `[x]` items include their evidence.

---

## Gates by User Story

> **Which user story activates each checklist item.** A user story is the unit of work; a
> gate is a condition to verify. Completing a story activates its items, which are marked
> `[x]` with evidence.
>
> The dependency graph is in section 3 of `docs/HU/INDEX.md`.

### The cycle

```
1. Choose the next user story from the dependency graph.
2. Implement its behavior and tests.
3. Verify the checklist items it affects and mark them `[x]` with evidence.
4. The story is done when its acceptance criteria pass.
```

**A gate is not implemented; it is verified.** Therefore, it makes no sense to "implement
Gate 2": implement **HU-01**, then verify the Gate 2 items it activates.

### Gate 2 — Security, by user story

| Gate 2 item | User story that closes it | When |
|---|---|---|
| Token validation uses the project's **JWKS** | HU-01 | Authentication adapter |
| Token validation checks the signature, `exp`, `aud`, and issuer | HU-01 | Authentication adapter |
| Invalid, malformed, or tampered tokens return 401, not 500 | HU-01 | Adapter tests |
| `service_role` is not used for end-user requests | HU-03 | User-administration adapter |
| The use case checks the user's role, not only the router | HU-02 | Permission use case |
| A user from another organization receives 403 or 404, never data | HU-02 | Permission use case |
| No response body contains a hash or internal column | HU-09 | Output DTOs |
| The browser validates the actual file type (magic bytes) | HU-06 | File upload |
| The file-size limit is enforced before reading the file into memory | HU-06 | File upload |
| Logs contain neither document content nor extracted text | HU-07 | Analysis pipeline |

**Gate 2 is not closed all at once.** Its items are activated across six user stories. The
gate closes when **no items remain unchecked**.

### Gates affected by each user story

| User story | Gates affected | Note |
|---|---|---|
| HU-01 Access and session | 2, 5, 7, 8, 9 | The only blocking story |
| HU-02 Roles and permissions | 2, 3.1, 8, 9 | Depends on HU-01 |
| HU-03 User administration | 2, 3.1, 3.3, 9 | Depends on HU-02 |
| HU-04 Engine configuration | 7, 12 | Does not depend on the session story |
| HU-05 Compatibility and download | 7 | Depends on HU-04 |
| HU-06 Upload and archiving | 1, 2, 3.4, 7, 8, 9 | Depends on HU-01 |
| HU-07 Document analysis | 2, 3, 6, 7, 8, 10 | Depends on HU-06 |
| HU-08 Job tracking | 3.2, 9 | Depends on HU-07 |
| HU-09 Results consultation | 2, 3.4, 4, 5, 8, 9, 10, 11 | Depends on HU-07 |
| HU-10 Reanalysis | 4, 5, 8 | The backend does not depend on HU-09; the detail-screen action does |
| HU-11 Extraction templates | 1, 7 | Practically precedes HU-07 |
| HU-12 Document deletion | 1, 3.4, 9 | Last; it depends on HU-06's archived file |

### Completed gates

| Gate | Items | Status |
|---|---|---|
| Gate 0 | 5 of 5 | Documentation read and work planned |
| Gate 1 | 11 of 11 | Schema, RLS, permissions, bucket, and functions applied and verified locally and in the cloud project |
| Gate 14 | 15 of 15 | Project skeleton built and verified |
| Gate 15 | 9 of 9 | Documentation current |

---

## Gate 0 — Before writing code

- [x] Read `docs/PRODUCT-CONTEXT.md`, `docs/ARCHITECTURE.md`, and `docs/PENDING-DECISIONS.md`;
      all are current and were consulted when writing each user story and ADR
- [x] Applicable ADRs are listed in section 10 of `docs/ARCHITECTURE.md` — 36 ADRs; each
      commit references its ADR in the footer
- [x] Open questions in scope are resolved or their assumptions are recorded in an ADR —
      15 DPs are closed; the 15 proposals (PP-01 through PP-15) have explicit assumptions
- [x] The iteration scope is stated in one sentence — section 1 of each user story and
      the body of each PR
- [x] Steps 1 through 10 of the `SKILL.md` quick start are planned — see section 3 of
      `SKILL.md` and section 6 of `docs/STARTUP.md` for the concrete order

---

## Gate 1 — Schema and migrations

- [x] Migrations apply cleanly to an **empty** database (`supabase db reset`) — verified on
      2026-11-28: the command applied migrations 001–005 and `seed.sql` without errors using
      Supabase CLI 3.4.0 / PostgreSQL 17
- [x] The migration history shows every version applied successfully — the five rows in
      `supabase_migrations.schema_migrations` were `001_initial_schema`,
      `002_row_level_security`, `003_roles_and_permissions`, `004_bucket_and_storage`, and
      `005_rpc_functions`
- [x] **There is one migration tool:** SQL files in `supabase/migrations/`; no Alembic or
      `alembic_version` table (ADR-32). Verified: `supabase db reset` applies that SQL
      directory and no `alembic_version` table exists
- [x] `supabase db push` applies the same schema to the Supabase project as was validated
      locally — verified on 2026-11-28 against project `risk-app` (`tygzjraxknlwyllkabid`):
      11 migrations applied with `supabase db push --remote`, and the cloud
      `supabase_migrations.schema_migrations` history showed all 11. Cloud state at the
      time: 17 tables with RLS, 17 with `FORCE ROW LEVEL SECURITY`, 49 policies, 14
      permissions, 3 roles, 1 template, and the private `documents` bucket
- [x] Automatic baselining is not enabled outside production adoption — verified: the
      repository contains no versioned references to `alembic` or `pg_dump`
- [x] No applied migration was edited afterward — verified: `schema_migrations` recorded no
      changes, and the only `db reset` was against the local development database
- [x] No trailing comma appears before a definition's closing `)` — verified: the five
      migrations applied without syntax errors
- [x] No partial-index predicate uses `now()` — verified: the partial indexes use
      `where status = ...` and `where deleted_at is null`, without `now()`
- [x] Every `uuid` column referencing `auth.users` has a foreign key and an `on delete`
      action — verified: all 8 columns reference `auth.users(id)` and use either
      `on delete cascade` or `on delete set null`
- [x] RLS is enabled on every table containing user data, verified with a real user — on
      2026-11-28, `pg_class.relrowsecurity` was `true` for all 17 `public` tables. Two real
      users in separate organizations (Team Alpha and Team Bravo) each saw only their own
      documents, organization, and profile. The anonymous user saw 0 rows. Organization
      isolation was also verified by granting and revoking `analyses.view_all` live (ADR-35)
- [x] JSONB columns queried by content have GIN indexes — verified: `chunks.structured_data`
      has `chunks_risks_gin`; the other JSONB columns (`extraction_templates.schema`,
      `document_analyses.risks`, and `audit_log.details`) are not queried by content in v1
- [x] **RPC functions are not reachable without a session** — verified on 2026-11-28: five
      RPC functions lived in `public` (the schema exposed by the Data API) as `security
      definer`, so the `anon` role could call them without a token and bypass RLS using the
      owner's privileges. `revoke_session` let an anonymous visitor revoke any session whose
      `session_id` they knew. The functions now live in `public` with a restricted ACL, and
      `anon` has no `EXECUTE` privilege (ADR-37). Cloud `has_function_privilege` checks
      returned `false` for `anon` and `true` for `authenticated` on all five functions.
      Over HTTP, a request with the publishable key and no token returned 401 with code
      `42501` from `POST /rest/v1/rpc/my_permissions`; an admin JWT returned 200 with the
      admin role's 14 permissions
- [x] **RPC functions are callable over HTTP** — verified on 2026-11-28: moving them to the
      `security` schema (ADR-36) made them unavailable because PostgREST resolves functions
      only in exposed schemas, which default to `public`; the response was `PGRST202`. They
      were moved back to `public` with a restricted ACL (ADR-37). In the cloud,
      `POST /rest/v1/rpc/my_permissions` returned 200 with a session and 401 without one;
      `POST /rest/v1/rpc/revoke_session` returned 403 with code `42501` when the session
      belonged to another user
- [x] The **`security` schema is inaccessible to `anon`** — verified in the cloud on
      2026-11-28: `has_schema_privilege('anon', 'security', 'usage')` and
      `has_function_privilege('anon', 'security.active_organization()', 'execute')` returned
      `false`, while both returned `true` for `authenticated`. The schema ACL was
      `{postgres=UC/postgres,authenticated=U/postgres}`
- [x] `FORCE ROW LEVEL SECURITY` is enabled on all 17 tables — verified on 2026-11-28:
      without it, the table owner (`postgres`, with `BYPASSRLS`) bypasses RLS. Privileged
      functions can still read the rows they need because they declare
      `set row_security = off` (ADRs 35 and 36)
- [x] The official Supabase advisor (`supabase db advisors`) reports no ERROR finding —
      verified on 2026-12-06 after migration `043`: the findings decreased from 56 to 29 on
      2026-11-28, and the ERROR that remained (a view that read with the privileges of its
      owner) was corrected. The six WARN findings that remain are the
      `multiple_permissive_policies` pair: six tables keep a read policy and a
      `for all ... using (false)` policy that denies the direct write. Permissive policies
      combine with OR, so the rows a signed-in user sees are the same either way; splitting
      the `for all` policy per command would silence the finding. Earlier fixes included:
      - `auth_rls_initplan` (37): 24 uses of `auth.uid()` in policies were wrapped in
        `(select auth.uid())`, a constant for the query planner. The remaining 9 uses are in
        `security` helper functions, which are already `stable`
      - `multiple_permissive_policies` (7): each `for all` policy was split into `for
        insert`, `for update`, and `for delete`. Permissive policies combine with OR; in
        `chunks`, a write condition was incorrectly affecting reads
      - `unindexed_foreign_keys` (16): an index was added for each foreign key. Without an
        index, each cascade requires a sequential scan of the referenced table
      - `unused_index` (14): the two indexes duplicating other indexes (`chunks_document_idx`
        and `analysis_document_idx`) were removed. The others remain: the advisor reported
        them as unused because the database was empty and the planner had no data
- [x] The cloud project has no ERROR advisor finding — verified on 2026-12-06 with
      `supabase db advisors --remote --type all --level warn`, after migration `043`. The 34
      WARN findings are intentional or pre-existing:
      - `authenticated_security_definer_function_executable` (27): the business RPC
        functions are `security definer` in `public` and must be callable by
        `authenticated`. The linter's remediation says to move them outside the exposed
        schema **only if signed-in users should not be able to call them**; here they must
        be able to (ADR-37)
      - `multiple_permissive_policies` (6): the same pair as in the local stack, on six
        tables
      - `auth_leaked_password_protection` (1): a Supabase Auth dashboard setting
        (HaveIBeenPwned), not a schema setting

---

## Gate 2 — Security

> **This gate closes in parts, not all at once.** Its items belong to six different user
> stories; each item is activated when its supporting story is complete. The item-by-item
> mapping is in **"Gates by User Story"** at the beginning of this document.
>
> Checked items are verified; unchecked items depend on behavior that is not implemented yet.

- [x] No secrets are present in source code or a versioned `.env` — `git check-ignore`
      covers `.env`; `.env.example` is versioned
- [x] Startup **fails** if `SUPABASE_URL`, `SUPABASE_ANON_KEY`,
      `SUPABASE_SERVICE_ROLE_KEY`, or another required variable is missing — without `.env`,
      `Config` raises `ValidationError` naming the missing variables
- [x] Token validation uses the project's **JWKS** (`{SUPABASE_URL}/auth/v1/.well-known/jwks.json`),
      not a symmetric secret. `SUPABASE_JWT_SECRET` is optional and applies only to projects
      using symmetric keys (HS256) (ADR-31). The token's `alg` header selects the algorithm:
      HS256 uses the secret; other algorithms use the project's JWKS
      (`backend/app/adapters/http/middleware.py`)
- [x] `service_role` is not used for end-user requests — reviewed throughout `backend/app`:
      the service key is only referenced in `config.py` (definition), `health.py` (a boolean
      that does not expose the key), and `scripts/bootstrap_admin.py` (administration,
      ADR-13). Profile requests forward the user's JWT
- [x] `service_role` is never exposed to the frontend or included in its bundle; only public
      `VITE_*` variables are sent
- [x] Token validation checks the signature, `exp`, `aud`, and issuer —
      `backend/tests/unit/test_token_validation.py` covers signature, `exp`, `aud`, `iss`,
      and `session_id`
- [x] Invalid, malformed, or signature-tampered tokens return 401, not 500 —
      `backend/tests/unit/test_auth_http.py` and `backend/tests/integration/test_session.py`
      cover all three cases
- [ ] No response body contains a password hash, token hash, or internal column
- [ ] The use case verifies the user's role, not only the router
- [ ] A user from another organization receives 403 or 404, never data
- [x] The browser validates the file's actual type (magic bytes `%PDF-`) before upload —
      `frontend/src/services/documentUpload.spec.ts` rejects invalid magic bytes; migration
      004 restricts the bucket MIME type. The backend does **not** claim to validate magic
      bytes: it never receives the file (see I-07 in the validation report)
- [x] The file-size limit is applied before reading the file into memory —
      `frontend/src/services/documentUpload.spec.ts` rejects files over 50 MB before reading
- [ ] Logs contain neither document content nor extracted text
- [x] CORS is not `*` when credentials are enabled — `Config` **rejects** `"*"` at startup
      with an explicit reason

---

## Gate 3 — Architecture (dependencies)

- [x] `domain/` imports nothing from `adapters/`, `application/`, or frameworks
      (verified by `import-linter`) — `lint-imports`: 4 contracts, 0 violations
- [x] No router (inbound adapter) calls a repository directly — routers call use cases through
      `Depends`; repositories are constructed in `deps.py`
- [x] No use case constructs HTTP schemas or depends on `Request`/`Response` — use cases
      return DTOs; `Request` and `Response` appear only in `adapters/http/`
- [x] No domain error is caught and rewrapped as a generic error —
      `adapters/http/error_handlers.py` maps `DomainError` using its `http_status`; exceptions
      are not rewrapped
- [x] The domain defines ports, not the infrastructure — `domain/ports/`; `import-linter`
      verifies that the domain does not import outward
- [x] Every declared port has at least one adapter implementation —
      `adapters/supabase/` includes profiles, sessions, audit, and health adapters
- [x] No ports are defined for third-party libraries that are not expected to change — only
      persistence, LLM engine, storage, queue, and clock (section 2.4 of `docs/ARCHITECTURE.md`)

---

## Gate 3.1 — Roles and permissions

- [ ] The use case checks permissions, not only the router
- [ ] A missing permission is **denied**; there is no "allow by default"
- [ ] A resource in **another organization** returns **404**, never its data
- [ ] A resource in the **same organization** without permission returns **403**, not 404 (ADR-30)
- [ ] The permission matrix is data-driven: adding a permission does not require redeployment
- [ ] A user without permission receives 403 on write routes as well as read routes
- [ ] `service_role` is used only by the user-administration adapter
- [ ] No business-data endpoint can reach the administration adapter
- [ ] Every provisioning operation is recorded in the audit log with its actor
- [ ] A user's role is resolved **per organization**: a user in two teams can have different
      roles in each
- [ ] A user can view their own profile and, when permitted, their organization's profile,
      but never a profile from another organization

---

## Gate 3.2 — Job tracking

- [x] `progress` is an integer from 0 to 100 and **never decreases** — `022_job_tracking.sql`
      enforces the range and uses `greatest`; `backend/tests/integration/test_jobs.py`
- [x] `progress` is based on known work fractions, not elapsed time —
      `frontend/src/views/DocumentAnalysisView.vue` derives it from chunks and stages;
      `DocumentAnalysisView.spec.ts` verifies the current and total chunk counts
- [x] The server calculates `duration_ms`, not the client — the `report_job` and
      `save_analysis` RPCs use `now()`; `backend/tests/integration/test_jobs.py` verifies
      persisted job data
- [x] A client who does not own a job cannot report its progress —
      `backend/tests/integration/test_jobs.py`
- [x] The client reports progress **through the endpoint**, not by writing to the database —
      the frontend uses `POST /api/v1/jobs/{id}/progress`; migration 025 restricts direct
      activity writes
- [x] A job without a heartbeat for more than N minutes is marked `interrupted` and releases
      the document — lazy expiration in `022_job_tracking.sql`; `backend/tests/integration/test_jobs.py`
- [x] The client processes **multiple queued documents** one at a time without blocking the
      interface — `frontend/src/services/analysisQueue.ts` and
      `frontend/src/views/DocumentAnalysisView.spec.ts`
- [x] The UI shows the percentage, current step in plain language, and elapsed time —
      `frontend/src/views/JobsView.vue` and `frontend/src/views/JobsView.spec.ts`; the progress
      and the step are shown while the attempt runs, and a finished attempt shows its status and
      its elapsed time instead of a step that repeats the status

---

## Gate 3.3 — User creation

- [ ] User creation requires the `users.manage` permission
- [ ] A cryptographically secure generator creates the temporary password; not `random`
- [ ] The account is created **confirmed** (`email_confirm = true`) and the temporary
      credential is sent by email. Without confirmation, sign-in returns "email not
      confirmed" and the credential is unusable (HU-03 §5)
- [ ] The profile is marked `must_change_password = true`
- [ ] The frontend requires a password change at first sign-in
- [ ] The **email body** is never logged; logs record only that the email was sent
- [ ] The development email adapter supports testing this flow without a provider
- [ ] User creation, role changes, and deactivation are recorded in the audit log with the actor
- [ ] A non-admin user receives 403 from administration endpoints

---

## Gate 3.4 — File storage

- [x] The bucket is **private**; there are no public URLs — migration
      `004_bucket_and_storage.sql` sets the `documents` bucket to `public = false`.
      `backend/tests/integration/test_documents.py` verifies that downloads use a short-lived
      signed URL
- [x] The bucket declares `file_size_limit` and `allowed_mime_types` — migration
      `004_bucket_and_storage.sql` sets 50 MB and `application/pdf`
- [x] The backend validates declared size and type before registration; the browser validates
      magic bytes, and Storage enforces MIME type and size — `backend/tests/integration/test_documents.py`
      verifies rejection with 413 before row creation; `frontend/src/services/documentUpload.spec.ts`
      verifies magic bytes and the 50 MB limit before reading
- [x] `storage.objects` policies cover insert, select, and delete — migrations 004 (insert,
      select, delete), 018 (select), 019 (insert), and 020 (select and update).
      `backend/tests/integration/test_upload_retry.py` verifies that an unarchived document's
      object can be replaced but an archived document's object cannot
- [x] The object key is `{organization_id}/{user_id}/{document_id}.pdf` —
      `backend/tests/integration/test_documents.py` verifies the complete path returned at
      registration
- [x] A user from another organization cannot read, download, or list files —
      `backend/tests/integration/test_documents.py`; migration 018
- [x] A signed download URL lasts at most **1 hour** and is issued by the backend —
      `backend/tests/integration/test_documents.py` verifies `expires_in == 3600`; the
      signature is issued by `backend/app/adapters/storage/supabase.py`
- [x] Signed-URL generation is recorded in the audit log —
      `backend/tests/integration/test_upload_retry.py` verifies registration, archiving, and
      download audit events
- [x] **The file does not pass through the backend**: the native SDK uploads it directly from
      the browser to Supabase Storage with a JWT and RLS (ADR-45) —
      `frontend/src/services/documentUpload.spec.ts` verifies the Storage upload; the API
      schema `backend/app/adapters/http/schemas/documents.py` accepts metadata only
- [x] Deleting a document **also deletes its stored file** —
      `backend/tests/integration/test_delete_document.py` verifies that the object is absent
      and its old signed URL returns 404; the same file verifies owner/admin RLS. The unit
      tests verify that a Storage failure does not mark the document as deleted
- [x] **No base64 is stored in the database.** The row stores only the path, hash, size, and
      MIME type — migration 001 defines `file_path`, `sha256_hash`, `size_bytes`, and
      `mime_type`; the document API accepts metadata only
- [ ] A 100-page PDF uploads successfully — verify the limit with a real 30 MB file, not a
      100 KB test file

---

## Gate 4 — Use cases

-- [ ] Each use case returns a DTO, not a raw domain entity — the new HU-10 use cases
      (`OpenReanalysis`, `QueryReanalysisStatus`, `CompareDocumentAnalyses`) return DTOs; this
      remains open because `application/use_cases/jobs.py` returns the raw job row
- [x] SQL column lists are shared constants, not duplicated per query —
      `adapters/supabase/columns.py` defines columns for documents, document analyses,
      analysis history, profiles, roles, and engine configuration
- [x] Dependent writes occur in the same transaction — the `save_analysis` RPC (migration
      021) writes chunks, analysis, history, document, and job together; `open_reanalysis`
      (migration 027) opens the job and changes the document status in one call
- [x] An auto-commit write is not mixed into a transaction block — the backend does not open
      explicit transactions (`SKILL.md` 6.1): each write is one call, and dependent writes
      use an RPC
- [x] Bulk inserts are used instead of N individual inserts — `save_analysis` inserts all
      chunks with one `insert ... select from jsonb_array_elements(p_chunks)`
- [x] The analysis pipeline does not run inside an HTTP request — ETL and the LLM run in the
      browser, including reanalysis; the backend only persists the processed result

---

## Gate 5 — Errors and contract

- [x] Each domain error maps to its expected status code (400/401/403/404/409/500) —
      `app/domain/errors.py` covers 400, 401, 403, 404, 409, 500, and 503;
      `tests/unit/test_errors.py`
- [x] Integrity violations are dispatched by the exact SQLState code, not exception class —
      `adapters/supabase/client.py` maps `42501` by code
- [x] Success and error responses use the same envelope — `adapters/http/responses.py` builds
      the same shape for success and error; `tests/unit/test_envelope.py`
- [x] Error envelopes include a machine-readable identifier, not only prose — `errors[].code`
      uses codes such as `unauthenticated`, `profile_not_found`, and `session_not_revocable`
- [x] Timestamps are serialized as ISO 8601 (RFC 3339) —
      `adapters/http/responses.py` serializes them as RFC 3339 with `Z`
- [x] ISO 8601 is verified on the **actual response body**, not only in configuration —
      `tests/integration/test_envelope.py` checks the JSON returned by the API
- [x] JavaScript `new Date(value)` returns the correct year —
      `frontend/src/api/envelope.spec.ts` verifies the RFC 3339 value with `Z`; a Unix epoch
      in seconds would produce a date in 1970
- [x] Booleans are `true`/`false`, not `0`/`1` or `"true"` — the profile DTO exposes
      `must_change_password` as a boolean
- [x] Nulls are explicit `null`, not missing keys or `"null"` — the envelope returns
      `data: null` and `errors: null`, never missing keys
- [ ] Pagination returns metadata, not a bare array
- [x] `page` defaults to 1; `size` defaults to 20, is capped at 100, and is clamped rather
      than rejected — the use case clamps the size

---

## Gate 6 — ETL and LLM

- [ ] A PDF without a text layer is reported as an explicit error, not an empty analysis
- [ ] The file's `sha256` hash is calculated and persisted
- [ ] Chunks cover every page, with no gaps beyond the configured overlap
- [x] **Chunk size is derived from the model's context window**, not hard-coded —
      `floor((window - reserved) / tokens_per_page)`, with no magic numbers (`SKILL.md` 10.2)
- [ ] Frontend and backend chunking use **the same algorithm** (persisted page ranges match
      calculated ranges)
- [ ] Reduce is **hierarchical**: partial summaries are grouped into batches that fit the
      context window
- [ ] LLM output is validated against the template schema **before** persistence
- [ ] Invalid JSON triggers a bounded retry and, when exhausted, a domain error
- [ ] The Reduce phase receives partial summaries, not the full document
- [ ] The default temperature for risk analysis is low (0.1)
- [ ] The pipeline is idempotent: reprocessing a completed document does not duplicate rows
- [ ] Progress is displayed per chunk (the user waits on their own device, not the server)
- [ ] No LLM call leaves the controlled environment (verify the adapter's network configuration)

## Gate 7 — Frontend

> **The design system is in [`docs/FRONTEND-ARCHITECTURE.md`](docs/FRONTEND-ARCHITECTURE.md).**
> It is the source of truth for the frontend: palette, typography, components, screen map,
> and the restrictions in section 3. Design-related items below are checked with
> `npm run verify:design` (from `frontend/`), which also runs as part of `npm run build`.

- [x] The palette matches section 4 of `docs/FRONTEND-ARCHITECTURE.md`: blue and white in
      two modes — verified 2026-11-28: `styles.css` declares each token **once** in `@theme`
      and the mode (`--mode-*`, set through `data-theme` on `<html>`) selects its value.
      Both modes define five surfaces, two borders, four text levels, an action blue, and
      four semantic colors with subtle backgrounds
- [x] **Both modes are designed together, not one after the other** — verified 2026-11-28:
      WCAG contrast calculations across the blue color space found that **no** color meets
      all four thresholds at once (text on dark, text on light, white on top, black on top).
      Therefore, the brand blue has two tokens: `--color-primary` (button background) and
      `--color-primary-text` (blue text). With one token, a link on a light screen over a
      dark background would have a 2.97:1 ratio
- [x] **Both modes meet minimum contrast** — verified 2026-11-28: `npm run verify:design`
      checks **20 token pairs** in both modes (4.5:1 for normal and blue text, 3:1 for
      control borders, and 4.5:1 for semantic text over its subtle background). It checks
      **all four surfaces** in each mode, not just the background; `--color-surface-3` is
      the worst case because selected elements use it
- [x] **The four text levels are visually distinct** — verified 2026-11-28: the fourth
      level (`--color-text-4`) is a **mode-specific neutral gray** (`#A3A3A3` in dark mode,
      `#4D4D4D` in light mode), not a more muted blue. A blue that meets 4.5:1 on
      `--color-surface-3` falls within the perceptual range of `--color-text-3`, making the
      two levels look alike. Before the change, contrast ranged from 3.03:1 to 4.43:1.
      `npm run verify:design` checks progression by **hue** (blue channel minus red channel),
      because gray and blue have nearly equal luminance and their contrast ratio is always
      about 1.00:1
- [x] **Only the shell declares `main` and its padding** — verified 2026-11-28: the user,
      organization, and engine-configuration views had their own `<main class="p-5">` inside
      `AppShell`, which already provides a `<main>` with 20 px padding. This is hard to see
      on a standalone screen (the content looks fine, but has 40 px padding); the difference
      becomes apparent between adjacent screens. Public screens (sign-in and credential
      change) declare their own `<main>` because they are outside the shell
- [x] **The sign-in screen fills the viewport and explains what happens to the document** —
      verified 2026-11-28: it was a 384 px form centered in a 1440 px viewport, leaving 73%
      empty. It now has two columns: an informational panel on the left (46%,
      `--color-surface` background, 1 px right border) and sign-in on the right. The panel
      contains **verified facts** from section 3 of `docs/PRODUCT-CONTEXT.md`: analysis runs
      in the browser, no data is sent to third-party APIs, and the file is archived in
      private storage. No figures or promises. At 375 px, the panel disappears and the
      privacy notice remains below the form
- [x] **The theme is applied before rendering** — verified 2026-11-28: `stores/theme.ts`
      reads the `localStorage` preference and sets `data-theme` on `<html>` from `main.ts`
      before mounting the application, avoiding a flash. Seven tests in `stores/theme.spec.ts`
- [x] **The theme does not follow the operating system** — this is a project decision, not a
      user preference. The default is **dark**
- [x] **No glassmorphism**: no `backdrop-blur`, `backdrop-filter`, or translucent background
      in `frontend/src` — `npm run verify:design` checks this
- [x] **No shadows**: no `shadow-*` or `drop-shadow*` classes in `frontend/src` — checked by
      `npm run verify:design`
- [x] **No gradients**: no `bg-gradient-*` or `linear-gradient` in `frontend/src` — checked
      by `npm run verify:design`
- [x] **No emoji** in source code or visible interface text — checked by
      `npm run verify:design`
- [x] **Tailwind's radius scale is zeroed** (`--radius*` set to `0px` in the `@theme` block
      of `styles.css`), so default radius utilities do not create rounded corners — verified
      2026-11-28 by compiling Tailwind 4.3.5 with the actual `@theme`; all 12 checked
      utilities behave as described in section 15.1 of `docs/FRONTEND-ARCHITECTURE.md`
- [x] **Rounded corners are used only where they add value**: `rounded-full` only on the
      avatar and toggle knob; `rounded-badge` and `rounded-bar` only in their components —
      checked by `npm run verify:design`. Currently the theme toggle knob is the only
      `rounded-full` use and is one of the two permitted cases
- [x] The theme is **custom**: CSS sets `color-scheme` by mode (`dark` or `light`), not
      `light dark` — verified 2026-11-28
- [x] No fonts are loaded over the network: no `@font-face` or link to a font CDN — verified
      2026-11-28; the `@theme` block uses system fonts
- [ ] Capability detection (WebGPU, memory) occurs **before** file selection
- [ ] Without WebGPU, the UI shows an explicit message, not a later failure
- [ ] Model download requires explicit consent and uses `navigator.storage.persist()`
- [ ] The model is stored in Cache API / IndexedDB, **not cookies**
- [ ] ETL and the LLM run in a Web Worker without blocking the interface
- [x] The HTTP client centralizes the token: no `fetch` call writes the header manually —
      `frontend/src/api/client.ts` is the only code that writes the `Authorization` header;
      `client.spec.ts` verifies this
- [x] API types are generated from OpenAPI; there is no `any` — `npm run api:types` reads
      `backend/tests/contract/openapi.json` and generates `frontend/src/api/types.ts`
- [ ] The PDF is never serialized or sent through the primary flow
- [ ] Reusable components from section 10 of `docs/FRONTEND-ARCHITECTURE.md` exist in
      `frontend/src/components/` and are not reimplemented in views — partial: `TextField`,
      `Button`, and `ThemeToggle` exist and are used by both sign-in screens; the remaining
      inventory is created with the user story that needs it

---

## Gate 8 — Tests

- [x] The domain and use cases have unit tests that require neither a database nor network —
      116 tests in `backend/tests/unit/`
- [x] Integration tests run against real Supabase (`supabase start`), not standalone
      PostgreSQL: Auth, PostgREST, and Storage are required to test isolation — 42 tests run
      against the local stack, including real Auth, PostgREST, and RLS
- [ ] A complete lifecycle test covers create → read → update → delete
- [x] Sign-in is rejected for inactive, locked, or deleted accounts —
      `tests/integration/test_session.py` covers inactive accounts and `TestLockedAccount`
      covers an account locked in Auth
- [x] Two simultaneous sessions both work — `tests/integration/test_session.py`
- [x] Logout immediately invalidates the token without waiting for expiration —
      `tests/integration/test_session.py` checks revocation on the next request
- [x] A revoked token is rejected on the next request — `tests/integration/test_session.py`
- [x] Attempting to revoke another user's session returns 403 or 404 —
      `tests/integration/test_session_revocation.py`
- [ ] The injection suite (SQL injection, XSS, Unicode, oversized input, wrong types) causes
      no 500 responses and destroys no data
- [ ] Cleanup assertions are explicit: "not 500" is insufficient; the table must still exist
- [ ] Concurrency (N simultaneous creations, N writes to one row) causes no lost writes or
      500 responses
- [x] Build/test commands **include** tests, not only production sources —
      `npm run build` runs `vue-tsc` and `vite build`; `npm run test` is separate. This is
      documented so no one confuses "compiles" with "tested"
- [x] The suite was rerun from a clean clone and rebuilt — clean remote clone, `uv sync`,
      `npm ci`, and all suites passing

---

## Gate 9 — Ready for the frontend

- [x] `/health` returns 200 without querying the database (liveness probe); `/ready` reports
      readiness, returning 503 if Supabase is unavailable or the schema is unapplied
      (readiness probe). Decision recorded in DP-16
- [x] Every route documents its method, path, request, and response — OpenAPI is generated
      from code and fixed by a snapshot; each route also has a docstring
- [x] The OpenAPI contract is stable (snapshot in `tests/contract/`) —
      `tests/contract/test_openapi.py` fails when the contract changes
- [x] Sign-in returns a token that can be used immediately — the Supabase SDK issues the
      token and `GET /api/v1/auth/me` returns the profile in the same session
- [x] Protected routes reject missing, malformed, and tampered tokens —
      `tests/unit/test_auth_http.py`
- [x] The document list returns pagination metadata — integration tests cover the list and
      pagination clamping behavior
- [x] Output DTOs expose no sensitive fields (verified against the actual response body) —
      integration tests verify that analysis responses omit the bucket path; the frontend
      detail-view test verifies it is not displayed
- [ ] Analysis registration returns 201/202 and persists the document
- [x] Document status can be queried — integration and frontend detail-view tests cover job
      progress, status, and page count
- [x] `GET /jobs/{id}` returns progress, current step, duration, and activities — integration
      tests verify monotonic/idempotent reporting and expiration against local Supabase
- [x] `GET /jobs` gives the interface access to the user's recent analyses — integration and
      `JobsView` tests
- [x] `GET /documents/{id}/analysis` returns DTO-mapped JSON with the executive summary and
      per-chunk summaries — integration test verifies that the bucket path is not exposed
- [ ] `POST /users` creates the user, assigns a role and organization, and records an audit
      event
- [ ] A user without `users.manage` receives 403 from `/users`

---

## Gate 10 — Privacy

- [ ] Analysis runs on the user's device; the original file is **archived in the project's
      private storage** and **deleted only when the document is deleted** (ADR-20)
- [ ] Extracted text appears in no logs, traces, or metrics
- [ ] Extracted text is persisted only in `structured_data` and `summary`, the requested
      results
- [x] The frontend bundle contains no secret keys — only public `VITE_*` variables; `.env`
      is not versioned
- [ ] The LLM adapter has no third-party API as a default destination
- [x] `service_role` is not used for end-user requests — ADR-33 confines it to
      `scripts/bootstrap_admin.py` for now; the user-administration adapter
      (`adapters/supabase/admin.py`) belongs to HU-03

## Gate 11 — Deployment

- [ ] The backend is stateless and holds no connections open between requests
- [ ] The execution path uses **no** TCP connection to PostgreSQL (PostgREST/RPC only), so
      migration to Cloudflare Workers is possible without code changes
- [ ] PostgreSQL `security definer` functions check permissions **inside** the function and
      set `search_path = public`
- [x] `backend/vercel.json` explicitly sets `maxDuration` per route and excludes tests from the
      bundle (`excludeFiles`). The **Python version is not declared in `vercel.json`**; it is
      defined by `requires-python` in `pyproject.toml` — configured and verified
- [ ] No primary-path endpoint accepts a request body larger than 4.5 MB
- [ ] The API responds in under 300 seconds under expected load (the function's default limit)
- [x] The `Dockerfile` builds and the image runs the backend locally — verified 2026-11-28:
      `docker build` succeeds, `docker run` starts the image, Docker `HEALTHCHECK` reports
      `healthy` with exit code 0, and `/health` returns 200 from outside the container. The
      process runs as `riskapp` (UID 1001), not `root`. The image is 337 MB: `uv` is excluded
      from the final stage and the download cache is cleared after installation. The virtual
      environment is 124 MB, mostly transitive Supabase SDK dependencies; removing them
      would require replacing a direct dependency (ADR-05), so they remain
- [ ] Production environment variables are configured in the provider, not a versioned file
- [x] **Dependencies are exactly pinned** and match installed versions — ADR-27: a stack
      that moves on its own silently breaks. Verified against `node_modules` and `.venv`

**Free-demo profile** (only when deployment uses free plans):

- [ ] The Supabase project is **not paused** for inactivity (restore it before the demo, not
      during it)
- [ ] The included SMTP limit is **2 emails per hour**, sent only to the team; use another
      process to create demo users
- [ ] The **50 MB per-file** limit was tested with a real 100-page PDF, not a small test file
- [ ] Usage of the 1 GB bucket is monitored so it does not fill during the demo
- [ ] Commercial use was checked; Vercel Hobby is not applicable for commercial use

---

## Gate 12 — Provider changes

These items apply when changing an engine, storage provider, or deployment. **A provider
change does not change use-case code.**

- [ ] If the LLM engine moves to a hosted provider, an **ADR** records the provider, data
      sent, and approver
- [ ] A hosted engine is **not the default**; the system starts with the local engine
- [ ] The execution mode is shown to the user and never changed silently
- [ ] The new model's context window **recalculates** chunk size; no hard-coded values
- [ ] A replacement storage adapter preserves the same rules: private bucket, short-lived
      signed URL, deletion with the document, and no base64
- [ ] A deployment change keeps the same adapters; only composition changes

---

## Gate 13 — Vulnerability and penetration-test management (HU-13)

> **Status: mixed.** The lifecycle, XLSX/JSON/CSV reports, penetration-test tracking, basic
> email, and PDF responses have automated tests. Custom templates remain open in PP-27; PDF
> response-object cleanup when deleting a report and visual validation of the full flow are
> also pending.
>
> PP-15 is closed (ADR-58); PP-24, PP-25, and PP-26 are also closed (ADRs 54 and 59).
> ADR-62 records authenticated exports limited by RLS. Custom editable email templates
> remain open.
>
> This gate draws on two sources:
> - `docs/VULNERABILITY-TRACKER-REFERENCE-ANALYSIS.md` — analysis of the reference prototype,
>   which showed how a managed finding is represented.
> - `docs/ANALYSIS-RESULT-CONTRACT.md` — the established analysis-result contract.

### 13.1 Data model

- [x] **PP-15 is closed** — response and date recorded in `PENDING-DECISIONS.md`; ADR-58
- [x] Data model decided: `risks` and `risk_history` tables, separate from JSON evidence — ADR-58
- [x] Migration **031** applied to an empty database — `supabase db reset`, 2026-11-30; it
      also backfills current analyses
- [x] Six status values are defined — migration `031_risk_management.sql`; no transition
      machine is invented
- [x] Assignee is free-form human data; they need not be a system user — `text` column, HU-13 §5
- [x] Target date is optional — nullable column and tests for risks without a date
- [x] `acceptance`/`remediation` decisions require a date — use-case and RPC validation plus
      unit and integration tests
- [x] History is append-only — RLS denies direct writes; RPCs only insert, and no edit/delete
      endpoint exists
- [x] History references `risk_id`; stable uniqueness remains `(document_id, key)` — migration 031
- [x] Report metadata is stored in `documents`, and clone origin in `pentest_origin_id` —
      migration 032 and ADR-54
- [x] The default owner is assigned only when findings are inserted; reanalysis preserves
      human-managed fields — migration 032
- [x] Tracking belongs to the report and associates multiple vulnerabilities — migration
      033, RPC, and `tests/integration/test_risks.py`
- [~] Multiple private PDF responses per vulnerability and penetration test — association
      with a vulnerability is verified by
      `backend/tests/integration/test_risks.py::test_private_pdf_responses_are_associated_with_vulnerability_and_pentest`;
      association with a penetration test is implemented in that test and migration 038 is
      applied locally, but it still needs to run with integration environment variables set
- [ ] Deleting a report also deletes its associated PDF response objects — the `responses`
      bucket still needs to be integrated into the safe document-deletion flow (ADR-57)

### 13.2 Business rules

> Each rule below came from the reference prototype. Copying rules without understanding
> them causes silent failures.

- [x] **An expired acceptance requires follow-up again.** "Accepted" is not terminal; it is
      a dated decision that must be renewed
- [x] **Closing requires a closure-validation comment.** Without it, "Closed" is a click
      without consequences
- [x] **Acceptance requires both a decision type *and* an expiration date.** Acceptance
      without a date is eternal
- [x] **A risk cannot be closed without a comment**, and the backend rejects it — unit and
      integration tests
- [x] **History is append-only**: no endpoint edits an entry — HU-13 router and RLS
- [x] The use case and RPC validate the set of statuses; transitions are not restricted
      because no policy has been decided

### 13.3 Contract and integration with existing work

- [x] The contract's **risk wrapper** is preserved: `key`, `title`, `description`,
      `evidence`, and `confidence` remain unchanged
- [x] **Management fields** (status, assignee, date, decision) are added **without breaking**
      the contract: they use dedicated fields, as decided in section 13.1 (ADR-58)
- [x] `key` supports **risk-by-risk comparison** between two analyses of the same document
      (HU-10 7.6)
- [x] Previously saved analyses are **not invalidated** — migration 031 backfill and
      synchronization/reanalysis test
- [x] The backend validates the wrapper **as well as** its contents: unique key, evidence
      pages within the document and covered by a chunk, and an allowed `confidence` value —
      existing HU-07 validation also runs in `tests/unit`

### 13.4 Report exports

> ADR-62 adds authenticated downloads of general and detailed reports. These are not
> restorable backups; they are read-only exports of the data visible to the user.

- [x] The use case generates general and detailed reports grouped by report —
      `tests/unit/test_risks.py::test_general_report_groups_by_document_and_detail_omits_internal_key`
- [x] The query requires permission and reads from the visibility-scoped repository —
      `test_report_requires_permission_before_reading` and the Supabase adapter
- [x] The detailed DTO omits internal keys and UUIDs — covered by the general-report test
- [x] CSV neutralizes prefixes that could be interpreted as formulas — CSV formula-prefix
      tests
- [x] The router generates XLSX, JSON, and CSV — authenticated local smoke test:
      `GET /api/v1/risks/reports?type=general&format={json,csv,xlsx}` returned HTTP 200 for
      all three formats (2026-11-30)
- [-] JSON export is restorable — it is not a backup; it is a read-only export (ADR-62)

### 13.5 Email and response documents

> Sending and attachments have an initial verifiable flow. Custom reusable templates still
> need to be specified and implemented (PP-27).

- [x] Tracking is saved before sending and is not lost if email delivery fails —
      `RegisterPenetrationTestTracking`; persistence and delivery are separate
- [x] Sending supports multiple recipients and records the result — migration
      `034_tracking_email_status.sql` and SMTP integration test in `test_risks.py`
- [x] The base template includes the report name, selected vulnerabilities, and owner details
      — SMTP adapter/use case and email integration test
- [ ] Reusable templates have documented scope and permissions (PP-27)
- [x] Email uses an outbound port/adapter; the body is not logged — email notifier and SMTP
      notifier
- [x] SMTP failures log a technical category without recipients or message body — SMTP unit test
- [x] Docker SMTP points to Inbucket at `host.docker.internal:54325`; inbox at
      `http://127.0.0.1:54324` — authenticated local email was received in Mailpit
      (2026-11-30)
- [x] Multiple private PDF responses can be uploaded per vulnerability and viewed from
      `/follow-ups` — `responses` bucket, RLS, migration 035, and HU-13 view
- [ ] Deleting a report removes its PDF responses from the bucket — not implemented; do not
      mark attachment retention/deletion complete
- [x] The primary owner is entered as report data — `NewDocumentView.vue` form, contract,
      and registration validation
- [x] Penetration tests are grouped by service/version and can be selected to view findings
      — risks view and frontend tests
- [x] A report can be created and cloned as the next version without copying vulnerabilities
      — report endpoints and integration tests
- [x] Document upload requests metadata and report association — document form and integration tests

---

## Gate 14 — Project skeleton

> Verify that the project **starts and passes checks** before business logic exists. A
> skeleton that does not compile is worse than no skeleton: it creates a false sense of progress.

- [x] `uv sync` creates the environment with **Python 3.14.10** — the ADR-28 pin, not 3.15
- [x] `npm install` installs the frontend with **TypeScript 6.0.3** — the ADR-28 pin, not 7
- [x] `uv run ruff check .` passes
- [x] `uv run mypy app` passes
- [x] `uv run lint-imports` reports **4 contracts, 0 violations**
- [x] `uv run pytest -m unit` runs **only** tests that do not use a database or network
- [x] `npm run lint` passes
- [x] `npm run typecheck` passes
- [x] `npm run test` passes
- [x] `npm run build` builds
- [x] **The app starts without configuration** and fails with a message naming the missing variables
- [x] The app exposes a **health router** (`/health`, `/health/config`) — the container's
      `HEALTHCHECK` calls it, so it must exist before the Dockerfile. It is the only route
      without a token and exposes no configuration values; it reports whether variables are
      present, never their values. Verified 2026-11-28 with six tests
- [x] **The app starts with configuration**, and the JWT issuer is derived from
      `{SUPABASE_URL}/auth/v1`
- [x] Each side's `.env.example` is versioned; `.env` never is
- [x] The startup guide (`docs/STARTUP.md`) matches the available commands
- [x] The **documented folder tree** matches the actual tree; empty folders use `.gitkeep`
      because Git does not track empty folders

---

## Gate 15 — Documentation

> Documentation is this project's deliverable before code. An ADR that is not updated does
> not exist.

- [x] All four status markers are defined consistently in `docs/PRODUCT-CONTEXT.md` and
      `AGENTS.md` — four, not three
- [x] Every ADR has a date and rationale; changing one requires updating the table
- [x] Every open proposal has an **impact** and an **explicit assumption**
- [x] Section references (`section N.M`) resolve to actual headings
- [x] Links and internal anchors resolve
- [x] The documentation checker reports no new findings
- [x] `docs/ANALYSIS-RESULT-CONTRACT.md` exists and is referenced by `ARCHITECTURE.md`,
      `SKILL.md`, HU-07, and HU-10
- [x] Every cloned-repository reference has an analysis in `docs/` — completed for
      `vulnerability-tracker`; the clone itself was removed on 2026-12-03 and
      `docs/VULNERABILITY-TRACKER-REFERENCE-ANALYSIS.md` is the record

---

## Gate rule

> If an item fails, the deliverable is not ready. A frontend built on an incomplete API
> absorbs each gap as if it were its own error, and diagnosis becomes harder.

> Conversely, **a checked box without evidence does not count as complete.** It is a promise,
> not verification.
