# Validation Before Initialization — Risk-app

> **Temporary analysis document (does not modify existing files).**
> **Review date:** 2026-11-27
> **Scope reviewed:** `README.md`, `AGENTS.md`, `SKILL.md`, `CHECKLIST.md`, `CONTRIBUTING.md`, `.gitignore`, `docs/PRODUCT-CONTEXT.md`, `docs/ARCHITECTURE.md`, `docs/PENDING-DECISIONS.md`, `docs/HU/INDEX.md`, and `docs/HU/HU-01` through `HU-10`.

---

## 1. Executive Summary

The **Risk-app** specification has an outstanding foundation in architectural clarity, traceability (RF, ADR, DP, HU, and Gates), and privacy focus. However, cross-checking the documents against one another and comparing them with the actual behavior of the chosen stack reveals **structural contradictions and technical gaps that would break implementation starting with the first migration and endpoints** if the code were initialized as it stands today.

### Findings Count

| Severity | Count | Summary |
|---|---|---|
| **Blocking** | 9 | Collision in `POST /api/v1/documents`, incompatibility of `Python 3.15.2` with Vercel Functions and `TypeScript 7.0.2` with `vue-tsc`, mismatch in immediate JWT revocation and `JWT_ISSUER`, `403` vs `404` contradiction with RLS, DDL out of sync with user stories, dual migrations with Alembic vs Supabase CLI, and a 2-minute cron on Vercel Hobby. |
| **Important** | 11 | Requirements without a user story (`RF-11`, `RF-25`), missing tables/endpoints (audit, sharing, initial password change, configuration deletion, cancellation), RLS failures in Storage and tables, incorrect block (`34` vs `~50`) and progress calculations, actual token-per-page limits, offline mode without defined storage, and CORS in Storage. |
| **Minor / Improvement** | 8 | Mixed Spanish/English naming in DDL, broken references in indexes and anchors, duplicates in catalogs, Spanglish (`reanalyze`), and missing initialization tools (`.env.example`, OpenAPI codegen, `import-linter`, `Vitest`, chunking golden tests). |

---

## 2. Blocking Inconsistencies (Fix Before Writing Code)

### B-01. Two Incompatible Flows Compete for `POST /api/v1/documents` and `POST /api/v1/jobs`
- **Where:**
  - Flow A: `docs/HU/HU-06-UPLOAD-AND-ARCHIVING.md` (§7.2, lines 170-197), `docs/ARCHITECTURE.md` (§5.7, lines 756-763), and `SKILL.md` (§9.4, lines 1205-1213).
  - Flow B: `docs/ARCHITECTURE.md` (§6.7, lines 995-999 and 1024-1028; §7, lines 1123 and 1133), `SKILL.md` (§1.4-1.5, lines 153-218; §6.1, lines 883-937; §10.4, lines 1536-1540), and `docs/HU/HU-07-DOCUMENT-ANALYSIS.md` (§7.5, lines 207-218).
- **What is wrong:**
  - In **Flow A (HU-06)**, `POST /api/v1/documents` is called **at the beginning** (before uploading the PDF and before analysis): it creates the record in `documents` (`status = 'in_progress'`), creates the `job`, and returns `201` with `{ document_id, job_id, signed_upload_url }`.
  - In **Flow B (HU-07 / SKILL / ARQUITECTURA §6.7)**, `POST /api/v1/jobs` (`queued`) is called first, then the browser performs the analysis, and **at the end** it calls **`POST /api/v1/documents`** (`201` or `202`), executing the Postgres function `save_analysis`, which runs `INSERT INTO public.documents ... VALUES (..., 'completed')`.
  - If both coexist, a document created at the beginning by HU-06 already exists in `documents` (and `HU-08` §7.1 line 184 also assumes that `POST /jobs` receives an existing `document_id`). Calling `POST /documents` at the end to insert another record would fail due to a duplicate hash or duplicate the document. Additionally, `SKILL.md` line 153 uses `202 Accepted` with `CreateAnalysisRequest`, while `HU-06` and `HU-07` expect `201 Created`.
- **What to change:** Uniquely separate the lifecycle:
  1. `POST /api/v1/documents`: registers the document (`in_progress`), validates metadata, and signs the upload URL (`201`).
  2. `POST /api/v1/jobs`: creates the job associated with `document_id` (`201`), or creates it together with step 1 if there will be no separate step.
  3. `POST /api/v1/documents/{id}/analysis` (or `PUT`): receives chunks, summaries, risks, and `job_id`; updates the existing document to `completed`, inserts `chunks` + `document_analyses`, and closes the `job` in a single transactional RPC (`201`/`200`).

---

### B-02. Pinned Versions Incompatible with the Chosen Tools
- **Where:** `docs/ARCHITECTURE.md` (§1.0, lines 24-39), `AGENTS.md` (§6), and `README.md` (§3, line 73).
- **What is wrong:**
  1. **Python `3.15.2` versus Vercel Functions:** Vercel build and function environments support Python **3.12, 3.13, and 3.14** (Python 3.15 is listed only as an image for Vercel Sandbox, not Vercel Functions). Pinning `requires-python = "==3.15.2"` may block or break deployment at level 2.
  2. **TypeScript `7.0.2` versus Vue `3.5.46` (`vue-tsc`):** TypeScript `7.0.x` (native Go port, `tsgo`) removed the compiler's legacy JavaScript API, which `vue-tsc` requires to type-check `.vue` files from the command line. Vue 3.5 with `vue-tsc` requires keeping **TypeScript 5.9 / 6.x** (`@typescript/typescript6`) or using **TypeScript 7.1+** (which introduces *content mappers* for SFCs).
  3. **PostgreSQL `16` vs `17`:** `README.md` line 73 says `PostgreSQL 16 (Supabase)`, while `ARCHITECTURE.md` line 36 and `AGENTS.md` §6 pin `PostgreSQL 17`.
- **What to add/change:** Validate in an ADR before creating `pyproject.toml` and `package.json`: evaluate **Python 3.14.x** (or verify the exact Vercel runtime before the first deploy), pin **TypeScript 5.9 / 6.x** (or `7.1+` if it already supports `vue-tsc` in the project), and standardize on PostgreSQL **17** in `README.md`.

---

### B-03. Immediate JWT Revocation and `JWT_ISSUER` Are Broken in the Authentication Design
- **Where:** `docs/HU/HU-01-ACCESS-AND-SESSION.md` (§4 line 94; §10 CA-11 lines 316-321), `CHECKLIST.md` (Gate 8, lines 205-206), `docs/ARCHITECTURE.md` (§7 line 1115; §8 line 1182), and `SKILL.md` (§5.2-5.3, lines 700-730).
- **What is wrong:**
  1. **Logout vs stateless JWT:** `HU-01` CA-11 and `CHECKLIST.md` Gate 8 require that after logout, *"the previous token no longer works on the next request, immediately, without waiting for expiration"*. In **Supabase Auth**, `signOut()` revokes the *refresh token*, but the *access token* (JWT) remains cryptographically valid until its `exp` (1 hour by default) if the backend only validates the signature, `exp`, `aud`, and `iss` locally (`SKILL.md` §5.2).
  2. **`JWT_ISSUER = "risk-app"` in `HU-01` line 94:** The actual issuer (`iss`) of a JWT issued by Supabase Auth is `<SUPABASE_URL>/auth/v1`. If the middleware requires `"risk-app"`, it will reject all real tokens with `401`.
  3. **`POST /api/v1/auth/login` listed in `ARCHITECTURE.md` line 1115:** This contradicts `HU-01` CA-03 (line 266: *"there is no endpoint that issues its own session token"*) and `AGENTS.md` §6.1.
  4. **JWT signing in new Supabase projects:** Recent Supabase projects use asymmetric keys (JWKS at `/auth/v1/.well-known/jwks.json`, `ES256`/`RS256`) in addition to or instead of `HS256` with `SUPABASE_JWT_SECRET`.
- **What to change:**
  - Remove `POST /api/v1/auth/login` from `ARCHITECTURE.md` §7 and `SKILL.md` §5.2 (login goes directly to the Supabase SDK in the frontend).
  - Correct `JWT_ISSUER` to `${SUPABASE_URL}/auth/v1` and provide for validation via JWKS in addition to `SUPABASE_JWT_SECRET`.
  - To meet CA-11/Gate 8's immediate revocation requirement, either have the backend query/verify the session in Supabase Auth (`auth.getUser(jwt)` or verification of a revoked `session_id`), or document a `session_id` revocation mechanism (when `POST /auth/logout` is called, store the revoked `session_id` until its `exp`, or reduce the access-token TTL in Supabase). Without this, CA-11 will fail in real tests.

---

### B-04. `403` vs `404` Contradiction and Its Technical Incompatibility with RLS
- **Where:** `SKILL.md` (§9.1, lines 1054-1056), `docs/ARCHITECTURE.md` (§5.5, lines 600-602), `CHECKLIST.md` (Gate 3.1, line 75), and `docs/HU/HU-02-ROLES-AND-PERMISSIONS.md` (CA-04, lines 329-334) **VS** `docs/HU/HU-09-RESULTS-CONSULTATION.md` (§7.3 line 194, SP-02, CE-02, CA-02 lines 284-289) and `docs/HU/HU-10-REANALYSIS-WITH-CURRENT-TEMPLATE.md` (SP-10 line 248).
- **What is wrong:**
  - Half the documents require returning **`403`** for an existing resource without permission (*"hides the difference between 'does not exist' and 'is not yours'"*), while `HU-09` and `HU-10` require **`404`** (*"an invisible document is indistinguishable from one that does not exist"*).
  - Additionally, if the backend forwards the user's JWT through PostgREST and **RLS filters the row** (for example, one belonging to another organization), Postgres returns **0 rows (`None`)**. The use case **cannot tell** whether the record does not exist or was hidden by RLS without using `service_role` (which is prohibited for end-user requests).
- **What to change:** Unify the rule in an ADR:
  - Resources in **another organization** (filtered by RLS): always **`404`** (prevents leaking existence across organizations).
  - Resources in the **same organization** for which permission is missing (for example `analyses.view_all` or `files.download`): explicitly define whether RLS filters by organization and the use case returns **`403`**, or whether both return `404`. Update `HU-02`, `HU-09`, `HU-10`, `SKILL.md`, `ARCHITECTURE.md`, and `CHECKLIST.md`.

---

### B-05. The DDL in `ARCHITECTURE.md` §5.1 Is Out of Sync with the User Stories and Breaks Basic Operations
- **Where:** `docs/ARCHITECTURE.md` (§5.1, lines 314-486) compared with `HU-02`, `HU-03`, `HU-06`, `HU-08`, `HU-10`, and `SKILL.md`.
- **Critical omissions detected in the current tables:**
  1. **`profiles` has no `active` (or `deactivated_at`) column:** `HU-03` (§7.1, §7.5, CA-11) and `HU-02` (CA-05) depend on deactivating/reactivating users and reading that state in the permission resolver without using `service_role` on every request.
  2. **`documents` has no `size_bytes`, `mime_type`, or `archived_at`:** `HU-06` (§6, lines 123-127) adds them, but they are absent from `ARCHITECTURE.md` §5.1.
  3. **`roles` has no `is_system` or `created_at`; `permissions` has no `name` or `created_at`:** `HU-02` (§6, lines 158 and 166) defines them, but they are missing from `ARCHITECTURE.md` §5.1.
  4. **`jobs` has no `last_heartbeat_at`, and `job_activities` has no `report_id` (idempotency key):** Without `last_heartbeat_at`, the maintenance task in `ADR-24` / `HU-08` cannot detect abandonment after 2 minutes (using `created_at` would fail because later reports do not update it). Without `report_id` (`unique (job_id, report_id)`), `HU-08` CE-06 / CA-08, covering network retries without duplicate rows, cannot be implemented.
  5. **`document_analyses` has no `model` (or `total_chunks`) column:** `analysis_history` does have `model` (`ARCHITECTURE.md` line 420), and `HU-10` EC-05 requires preserving each analysis's model when moving it to the history table.
  6. **Missing integrity foreign keys:** `profiles.role` and `organization_members.role` do not have `REFERENCES roles(key)`.
  7. **`deleted_at` is missing from every table except `documents`:** `README.md` line 173 and `SKILL.md` §4.1/§16 require `deleted_at` on all tables, but only `documents` has it in the SQL.
  8. **Missing `audit_log` table (`bitacora_auditoria`):** `HU-01`, `HU-02` (permission `audit_log.view`), `HU-03` CA-13, `HU-04` CA-10, and `CHECKLIST.md` Gate 3.1/3.3/3.4 require persisting and querying audit events, but the table does not exist in the data model and has no endpoint in `ARCHITECTURE.md` §7.
  9. **Missing database support for `documents.share`:** `DP-04`, `HU-02`, and `ARCHITECTURE.md` §5.5 state that the analyst sees *"their own and shared documents"*, but there is no `shared_documents` table or equivalent column.
  10. **Missing partial `UNIQUE` index on `documents(user_id, sha256_hash) WHERE deleted_at IS NULL** (if the policy is `409` for duplicates, as indicated by `HU-06` CE-08 and `SKILL.md` §1.5).
  11. **The `save_analysis` RPC (`SKILL.md` §6.1, lines 883-937)** references undefined functions (`user_can_access_document`, `user_organization`), omits `p_template_id`, `p_template_version`, and `p_model`, and does not account for reanalysis (`HU-10`: move `document_analyses` to `analysis_history` in the same transaction).

---

### B-06. Migration Tool Conflict: Alembic vs Supabase CLI
- **Where:** `AGENTS.md` §5, `CHECKLIST.md` Gate 1 (lines 26-28), `docs/ARCHITECTURE.md` §1.2/§5/§9.2, and `SKILL.md` §3.2-3.3 (lines 578-606).
- **What is wrong:** `SKILL.md` §3.2 lists both `supabase db reset` / `supabase migration new` and `uv run alembic upgrade head`. Using both against the same local database causes conflicts: `supabase db reset` runs `supabase/migrations/*.sql` and drops the `alembic_version` table, while Alembic does not natively manage deployment to Supabase Cloud (`supabase db push`) and does not usually coexist cleanly with `supabase/migrations/`.
- **What to change:** Choose **a single source of truth for migrations**:
  - **Recommended option with Supabase:** `supabase/migrations/*.sql` (plain SQL run with `supabase db reset` locally and `supabase db push` in CI/production), retaining a validation script against an empty database.
  - **Alternative:** Alembic alone against `DATABASE_URL` (including for `storage.buckets` and `storage.objects`), removing `supabase migration new` from the workflow. Record the choice in an ADR and update `AGENTS.md`, `SKILL.md`, and `CHECKLIST.md`.

---

### B-07. Contradiction About the Critical Privacy Requirement (Local File vs Storage)
- **Where:** `SKILL.md` (§14, line 2040), `CHECKLIST.md` (Gate 10, line 240), and `docs/PRODUCT-CONTEXT.md` (§4, line 139), compared with `ADR-20`, `AGENTS.md` §2.1, and `HU-06`.
- **What is wrong:**
  - `SKILL.md` line 2040 says: **`"The PDF is deleted when the pipeline finishes"`** (an obsolete rule predating `ADR-20` that contradicts `AGENTS.md` §2.1 and breaks `HU-10`).
  - `CHECKLIST.md` line 240 and `PRODUCT-CONTEXT.md` line 139 say: *"The original PDF does not leave the user's device in the main flow"*, whereas `ADR-20` and `HU-06` upload it directly to private Supabase Storage for archiving.
- **What to change:** Update those three lines to match `ADR-20` and `PRODUCT-CONTEXT.md` line 71: *"Analysis takes place on the user's device; the original file is archived only in private project-controlled storage and is deleted only when the document is deleted."*

---

### B-08. `SKILL.md` Examples Use SQLAlchemy TCP, Contradicting ADR-04 (PostgREST HTTP)
- **Where:** `SKILL.md` (§1.1 line 83, §1.6 lines 274-289, §6 lines 863-870) and `CHECKLIST.md` (§Gate 8, line 201).
- **What is wrong:** The normative repository and Unit of Work examples in `SKILL.md` use `sqlalchemy.ext.asyncio.AsyncSession` and `select(...)`, while `ADR-04` prohibits TCP/SQLAlchemy connections in the runtime path (only the PostgREST/RPC HTTP client). In addition, `CHECKLIST.md` line 201 calls for tests *"against real Postgres in Docker"* instead of `supabase start` (Postgres + Auth + PostgREST + Storage).
- **What to change:** Rewrite the examples in `SKILL.md` §1.6 and §6 using the Supabase / PostgREST HTTP client + RPC (and explain that `UnitOfWork` is reserved for atomic operations via RPC or future TCP implementations), and align `CHECKLIST.md` line 201 with `supabase start`.

---

### B-09. A 2-Minute Cron on Vercel Hobby Is Not Feasible on the Free Plan
- **Where:** `docs/ARCHITECTURE.md` (§9.4 line 1297, §9.5), `ADR-21`, `ADR-24`, and `docs/HU/HU-08-JOB-TRACKING.md` (§4 line 86: `heartbeat_timeout_ms = 120000`).
- **What is wrong:** `HU-08` expects a maintenance task (Vercel `cron`) to mark jobs without a heartbeat as `interrupted` after 2 minutes. On **Vercel Hobby** (the free plan selected in `ADR-21`), Cron Jobs are limited to **1 execution per day** (not per minute). In the free demo, any abandoned analysis would remain stuck in `in_progress` for up to 24 hours.
- **What to change:** Complement or replace the frequent cron with **lazy expiration on read/open** (in `GET /documents/{id}`, `GET /jobs/{id}`, and `POST /jobs` / `POST /documents`: if an `in_progress` job exists with `now() - last_heartbeat_at > 120 s`, atomically mark it `interrupted` before responding) or use `pg_cron` if available, documenting this limitation in `ARCHITECTURE.md` §9.5.

---

## 3. Functional, Security, and Technical Gaps (Important)

### I-01. Functional requirements without user stories (`RF-11` and `RF-25`) and obsolete statuses in `PRODUCT-CONTEXT.md`
- **`RF-11` (View and edit extraction templates):** It has no HU or editing/versioning endpoints (`PUT/PATCH /api/v1/templates/{id}`, activating a new version). In addition, `HU-04` line 59 refers to `HU-09`, where it is also absent.
- **`RF-25` (Delete a document and its file in Storage):** It has no HU. `HU-06` refers to `HU-09`, and `HU-09` §2 leaves it out of scope (*"deletion gate"*). Transactional handling between soft delete in `documents` (`deleted_at`) and hard delete in Supabase Storage remains undefined: if the PDF is deleted from the bucket but the record remains with `deleted_at`, it must be guaranteed that a document without a file can never be "restored," and rollback must be defined if the HTTP call to Storage fails.
- **`PRODUCT-CONTEXT.md` §7.1 (lines 338 and 342):** `RF-10` is still marked `[OPEN] DP-04` and `RF-14` is still `[OPEN] DP-11`, although both DPs are already closed in `PENDING-DECISIONS.md`.

### I-02. Gaps in table and `storage.objects` RLS policies
- **Isolation through `organization_members` vs. `profiles.organization_id`:** The example RLS policies (`ARCHITECTURE.md` lines 499-504 and 722-745) query `profiles.organization_id`. If a user belongs to two organizations (`organization_members`, `PP-01`), or if an `analyst` lacks `analyses.view_all`, querying PostgREST directly with their JWT would let them view documents and download files belonging to other analysts in their organization, bypassing the API permission matrix.
- **Missing `DELETE` policy on `storage.objects`:** `CHECKLIST.md` Gate 3.4 line 122 requires policies for `insert`, `select`, and `delete`, but `ARCHITECTURE.md` §5.7 shows only `insert` and `select`.
- **`files_insert` is too permissive:** The `files_insert` policy (`ARCHITECTURE.md` line 726) checks only the first segment (`organization_id`), not the second (`user_id = auth.uid()::text`). A user could write to another user's folder within their organization.
- **Download as `attachment`:** `HU-06` CE-07 requires `Content-Disposition: attachment` for PDFs with embedded JS. The `supabase_storage.py` adapter must use the `download=True` option when creating the signed download URL (otherwise Supabase serves it `inline`).

### I-03. Endpoints missing from `ARCHITECTURE.md` §7 compared with the HUs
The following endpoints required by the user stories and checklists are missing:
1. **`POST /api/v1/auth/change-password`** (or secure password-change confirmation): `HU-03` §7.2 step 5 states that the user changes their temporary password and `profiles.must_change_password` is cleared. If the frontend changes the password directly through Supabase Auth, it remains undefined how the backend verifies and clears that flag without allowing a user to arbitrarily disable it through PostgREST.
2. **`POST /api/v1/users/{id}/reenviar-credencial`:** Mentioned in `HU-03` SP-08 and EC-06 (generates a new temporary password, sets `must_change_password = true`, and resends the email).
3. **`DELETE /api/v1/configuration/model`:** Required by `HU-04` EC-06 and CA-04 to delete the personal configuration and return to the organization configuration.
4. **`POST /api/v1/jobs/{id}/cancel`:** Required for the `canceled` state defined in `jobs` (`ARCHITECTURE.md` line 464 and `HU-08` line 48).
5. **`GET /api/v1/audit-log`:** Required for the `audit_log.view` permission (`ARCHITECTURE.md` §5.5 and `HU-02` §4).
6. **`PUT/PATCH /api/v1/templates/{id}` and `GET /api/v1/documents/{id}/history`:** Required to manage template versions (`RF-11`) and query historical analyses (`HU-10` CA-02: *"the previous analysis remains available for consultation"*).
7. **Adjustment to `GET /api/v1/auth/me`:** Return effective `permissions: list[str]` along with the profile, so the Vue frontend can hide buttons/routes without exposing `GET /api/v1/roles` to non-administrator users (`HU-02` §7.3 restricts `/roles` to `organization.manage`).

### I-04. User provisioning flow (`HU-03`): conflict between `email_confirm = false` and temporary password
- **Where:** `docs/HU/HU-03-USER-ADMINISTRATION.md` (§5 assumption 4, §7.1-7.2) and `docs/ARCHITECTURE.md` (§5.6).
- **Problem:** In Supabase Auth, a user created with `email_confirm = false` **cannot sign in with `signInWithPassword`** until confirming their email (`Email not confirmed`). `HU-03` must specify:
  - How the `confirmation_link` is generated (`admin.generate_link` in Supabase requires care because a `signup`/`magiclink` link usually authenticates the user and confirms the account in one step, making the temporary password unnecessary or confusing).
  - The error path when the user attempts to sign in with the temporary password **before** clicking the confirmation link.
  - Where the `email` field comes from when listing users in `GET /api/v1/users` (`HU-03` §7.3), since `profiles` has no `email` column and read endpoints must not query `auth.users` without `service_role`.

### I-05. Incorrect chunk count (`34` vs. `~50`) and contradiction in progress calculation
- **Where:** `README.md` (line 146), `docs/PRODUCT-CONTEXT.md` (lines 153, 176, 301), `docs/ARCHITECTURE.md` (lines 834, 841, 851-852), `SKILL.md` (lines 1307-1321, 1341), and `docs/HU/HU-08-JOB-TRACKING.md` (lines 99-110, 254-256).
- **Details:**
  1. `SKILL.md` line 1314 says `4 pages` (`floor((4096-1200)/700) = 4`), while the rest says `3 pages`.
  2. The `calculate_pages_per_chunk` function in `SKILL.md` **does not receive `overlap_pages`**, although `PRODUCT-CONTEXT.md` and `ARCHITECTURE.md` say that `overlap_pages` is subtracted before division.
  3. With `tamano = 3` and `overlap = 1`, `paso = 3 - 1 = 2`. A 100-page document produces **50 chunks** (`ceil((100 - 1) / 2)`), **not ~34 chunks**. Reducing 50 summaries of ~200 tokens yields ~10,000 tokens (at least 3 batches in level 1).
  4. In `HU-08`, the formula on line 99 (`floor(completed_chunks * 100 / total_chunks)`) contradicts the stage table on lines 104-110 (`5%` extraction + `85%` map + `8%` reduce + `2%` persistence). The formula in `HU-08` must be unified using the stage weights.

### I-06. Real risk with local LLM: dense pages vs. 4096-token context window and `response_format` in WebLLM
- **Where:** `SKILL.md` (§10.2-10.3, lines 1300-1425) and `docs/HU/HU-07-DOCUMENT-ANALYSIS.md` (§4, §7).
- **Problem:**
  1. Estimating a chunk only by **page count** (`pages_per_chunk`) fails when a PDF has dense table pages or financial appendices (~2,000 to 3,000 tokens on a single page): 3 pages would exceed 4,096 tokens and the model would fail or truncate silently. **Required improvement:** add a safety limit based on text length/estimated tokens (`chars / 3.5` for Spanish text) that automatically subdivides a chunk if it exceeds `context_window - reserved_tokens`.
  2. `SKILL.md` line 1411 shows `response_format: { type: 'json_object', schema: schema }`, passing `schema` as an `object`. In `@mlc-ai/web-llm`, `schema` expects a **JSON string (`JSON.stringify(...)`)** and the XGrammar engine supports a limited subset of JSON Schema (the allowed JSON Schema constructs must be defined in `extraction_templates`, for example `additionalProperties: false`).
  3. The model catalogs in `HU-04` §4 and `PRODUCT-CONTEXT.md` §5.4 need to be aligned (for example, `PRODUCT-CONTEXT.md` lists 10 models while `HU-04` lists only 6), and they should note that `gemma-4-E2B-it-q4f16_1-MLC` requires `shader-f16` (this must be checked in `HU-05` before recommending it).

### I-07. Magic-byte validation is impossible on the backend without the file (`CHECKLIST.md` Gate 2 / 3.4)
- **Where:** `CHECKLIST.md` (lines 51 and 121) and `docs/HU/HU-06-UPLOAD-AND-ARCHIVING.md` (§2, §7.2).
- **Problem:** The API receives a small JSON body (`file_name, sha256_hash, total_pages, size_bytes`), never the PDF (the PDF uploads directly to the bucket). The backend can validate `size_bytes` (and later validate it against Storage), but **cannot inspect the actual magic bytes on the server** before signing the upload URL. `SKILL.md` §12.11 prohibits claiming defenses that the code does not implement.
- **What to change:** Clarify that magic-byte validation (`%PDF-`) occurs in the **browser** before upload (or optionally by sending the first header bytes for a second check) and in the bucket's `allowed_mime_types` policy in Storage, and adjust `CHECKLIST.md` to reflect this accurately. Also, in `POST /api/v1/documents/{id}/file`, the backend must query the object's metadata in Supabase Storage (existence, size, and stored real MIME type) before confirming `file_path`.

### I-08. Offline results queue (`HU-05` CA-11 and `HU-07` SP-09) without defined storage or session renewal
- **Where:** `docs/HU/HU-05-MODEL-COMPATIBILITY-AND-DOWNLOAD.md` (EC-07 and CA-11, lines 197 and 280-285) and `docs/HU/HU-07-DOCUMENT-ANALYSIS.md` (SP-09 and CA-12).
- **Problem:** The promise is that an analysis completed offline *"is queued for sending to the server when the connection returns."* However, it is undefined where this queue is persisted (it should be **IndexedDB**, not `localStorage`, given the size of 50-100 chunks plus summaries), how to prevent `job` from being marked `interrupted` while offline, and what happens if the JWT expires during the network outage.

### I-09. Missing CORS configuration in Supabase Storage and local packaging of the `pdf.js` worker
- **Where:** `docs/ARCHITECTURE.md` (§1.3, §5.7) and `docs/HU/HU-06-UPLOAD-AND-ARCHIVING.md`.
- **Problem:**
  1. Uploading files directly from the browser (Vercel origin) to Supabase Storage through a signed `PUT` requires configuring **CORS** in Supabase Storage / the project to allow `PUT`/`GET` from frontend origins; without it, uploads will fail in production.
  2. `pdf.js` uses its own Web Worker (`pdf.worker.mjs`). Loading it from an external CDN instead of bundling it locally with Vite breaks offline mode (`HU-05` CA-11) and introduces an unnecessary external network dependency.

### I-10. Risk of exceeding 4.5 MB in results `POST` for long documents (~200-250 pages)
- **Where:** `docs/ARCHITECTURE.md` (§9.3) and `docs/HU/HU-07-DOCUMENT-ANALYSIS.md` (EC-06, CE-04).
- **Problem:** A 250-page document with 3-page chunks and an overlap of 1 produces **125 chunks**. If `document_analyses.summaries` duplicates the `chunks` data in the same JSON payload sent to the backend, the payload doubles in size and could approach Vercel Functions' 4.5 MB limit. The client should not duplicate the complete `structured_data` array twice in the HTTP body; the Postgres RPC can build `document_analyses.summaries` or receive a single normalized structure.

### I-11. First administrator bootstrap and validation of `POST /api/v1/documents/{id}/file`
- **Where:** `docs/HU/HU-03-USER-ADMINISTRATION.md` (§5 assumption 1) and `docs/ARCHITECTURE.md` (§5.6).
- **Problem:** Inserting the first `admin` user directly into `auth.users` with SQL in a migration is fragile in Supabase (it requires coordinated rows in `auth.users` and `auth.identities` using GoTrue's internal format). It is better to define an idempotent bootstrap command/script that creates the first administrator using the Admin API (`service_role`) after applying migrations.

---

## 4. Minor Inconsistencies, Typos, and Naming

1. **Mixed language in SQL columns vs. `SKILL.md` / `AGENTS.md`:**
   - `ARCHITECTURE.md` §5.1 uses `created_at` and `updated_at` (English) alongside `deleted_at` (Spanish), while `SKILL.md` (§1.7, §4.1, §4.4, §16) uses `created_at` and `updated_at`. Unify to one language before creating the first migration.
2. **Divergent folders and class names in `SKILL.md`:**
   - `SKILL.md` uses `adapters/db/` (lines 100, 275), compared with `adapters/supabase/` in `ARCHITECTURE.md` line 236 and `SKILL.md` line 169.
   - `SKILL.md` §1.2 mentions `application/ports/` (which does not exist in `ARCHITECTURE.md` §3).
   - `HU-02` line 235 uses `DocumentDTO`, compared with `DocumentResource` in `SKILL.md` §1.8.
3. **Duplicated and incomplete permission catalog in `ARCHITECTURE.md` §5.5:**
   - `documents.share` is duplicated on lines 558 and 561.
   - `templates.view` and `model_configuration.view` appear in the catalog (lines 563-564) but are missing from the role matrix table (lines 575-588); they are present in `HU-02` §4.
4. **Broken numbering and cross-references:**
    - `ARCHITECTURE.md` §6 jumps from `6.7` (line 946) to `6.9` (line 1034) and then `6.8` (line 1046).
    - `HU/INDEX.md` line 96 cites *"gate 8 (ready for the frontend)"*, but this is **Gate 9** in `CHECKLIST.md` (Gate 8 is Testing).
    - `PRODUCT-CONTEXT.md` line 91 links to `#95-Profile-de-despliegue-la-demo-gratuita` to explain S3/SFTP storage adapters.
    - `README.md` line 237 uses `[PENDING]` while `AGENTS.md` §1.2 requires `[OPEN]`.
   - The former language policy required regional Spanish, but `HU-03`, `HU-05`, `HU-08`, `HU-10`, `SKILL.md`, and `CHECKLIST.md` mixed English and Spanish or contained typos. The current project policy requires English-only maintained content.
5. **`.gitignore` incomplete for the actual stack:**
   - Entries are missing for local Supabase (`supabase/.branches/`, `supabase/.temp/`), Vercel (`.vercel/`), coverage artifacts (`coverage.xml`), and temporary files (`*.tmp`, `*.tmp.md`, `*.mdtmp`).

---

## 5. New Technical Improvements Recommended Before Initialization

1. **Define the OpenAPI -> TypeScript type-generation chain:**
   - `SKILL.md` §11.2 requires generating types from OpenAPI rather than writing interfaces by hand. Add `openapi-typescript` + `openapi-fetch` (or equivalent) to the setup and an `npm run api:types` script that reads the `backend/tests/contract/openapi.json` snapshot in CI.
2. **Automate the hexagonal boundary with `import-linter` from commit 1:**
   - Configure `[tool.importlinter]` in `backend/pyproject.toml` with explicit contracts:
      - `domain` imports none of `application`, `adapters`, `worker`, `fastapi`, `pydantic`, `httpx`, or `supabase`.
      - `application` imports neither `adapters` nor `fastapi`.
3. **Shared golden tests for `chunking` and text cleaning between Python and TypeScript:**
   - Since the backend (Python) and frontend (TypeScript) cannot literally import the same code file, create a shared fixture file (for example, `the shared chunking golden fixture`) and run the same expected inputs/outputs in `pytest` and `Vitest`.
4. **Define frontend test tooling (`Vitest`):**
   - `AGENTS.md` §5 mentions `npm run test`, but `ARCHITECTURE.md` §1.3 does not define the runner or mocks for `WebGPU` / `WebWorker` / `Cache API`. Pin `vitest`, `@vue/test-utils`, and test adapters in `frontend/package.json`.
5. **Seed extraction template v1 (`PP-13`):**
   - Although the final risk fields depend on the client (`PP-13`), define the JSON schema for the generic v1 template now (exact structure of `extraction_templates.schema`, constraints compatible with XGrammar/dynamic Pydantic, and base Map and Reduce instructions) so end-to-end testing is possible from migration 001.
6. **Realistic health check at `/health`:**
   - Explicitly define what `GET /health` does in stateless PostgREST mode (a lightweight query to a public view/RPC or `roles` without exposing business data or using `service_role`, returning `200` or `503` if Supabase does not respond).
7. **Include `.env.example` files for backend and frontend before starting:**
   - Document all required variables from `ARCHITECTURE.md` §8 and the frontend's `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`, and `VITE_API_BASE_URL`.

---

## 6. Recommended Correction Order Before the First Code Commit

1. **Close technical initialization decisions (new ADR-28 / update ADR-01 and ADR-27):**
    - Pin a Python version compatible with Vercel Functions (`3.14.x`) and TypeScript compatible with `vue-tsc` (`5.9.x` / `6.x`, or `7.1+`).
    - Choose a single migration tool (`supabase/migrations/*.sql` vs. Alembic) and a session revocation strategy for logout (`CA-11`).
    - Unify the `403` vs. `404` policy so it is compatible with RLS.
2. **Correct the flow design and DDL before migration 001:**
    - Resolve the collision between `POST /api/v1/documents`, `POST /api/v1/jobs`, and the analysis-registration endpoint.
    - Complete the DDL in `ARCHITECTURE.md` §5.1 with all missing columns and tables (`active` in `profiles`, `size_bytes`/`mime_type`/`archived_at` in `documents`, `is_system`/`name` in roles/permissions, `last_heartbeat_at`, `report_id`, `model` in `document_analyses`, `audit_log`, `shared_documents`, complete RLS policies on tables and Storage, and a single language for timestamps).
    - Add the missing endpoints to `ARCHITECTURE.md` §7 (`change-password`, `reenviar-credencial`, `DELETE configuration/model`, `cancel job`, `audit_log`, `templates/{id}`, `history`).
3. **Complete RF coverage and adjust normative docs:**
    - Create or assign HUs for `RF-11` (templates) and `RF-25` (document and file deletion), and update the statuses in `PRODUCT-CONTEXT.md` (`RF-10`, `RF-14`).
    - Correct `SKILL.md` (remove SQLAlchemy examples, fix line 2040, correct `response_format.schema`, chunking formula with `overlap_pages`, and real token limit), `CHECKLIST.md` (magic bytes, logout, Postgres in `supabase start`), `HU-01` (`JWT_ISSUER`), `HU-08` (progress formula and lazy expiration of jobs without a heartbeat), and `README.md` (PostgreSQL 17, 50 chunks with overlap=1).
4. **Initialize the monorepo skeleton:**
    - `.gitignore`, `.env.example`, `backend/pyproject.toml` (with `import-linter`, `ruff`, `mypy`, `pytest`), `frontend/package.json` (with `vitest`, `openapi-typescript`), updated `vercel.json`, and `the shared chunking golden fixture`.
