# Local Setup

How to start Risk-app on a new machine. For details about **what** the product is, see
[PRODUCT-CONTEXT.md](PRODUCT-CONTEXT.md); for **how** it works, see
[ARCHITECTURE.md](ARCHITECTURE.md).

---

## 1. Requirements

| Tool | Version | Notes |
|---|---|---|
| Python | 3.14.10 | **Not 3.15.** Vercel does not offer it yet (ADR-28) |
| `uv` | 0.13 or later | Backend dependency manager |
| Node.js | 24 or 26 (LTS) | The actual minimum is set by `@supabase/supabase-js`: `>= 22` |
| npm | 11 or later | |
| Supabase CLI | 3.4.0 | v3 branch. The only migration tool (ADR-32) |
| Docker | Current | For `supabase start` |

The browser-based local mode requires **WebGPU**: Chrome and Edge 113+, Firefox 141+ on
Windows, Safari 26 on macOS Tahoe 26 / iOS 26.

---

## 2. Backend

```bash
cd backend

# Local configuration. `.env` is never committed.
cp .env.example .env
# Edit `.env` and add the URL and keys for your Supabase project.
# For opt-in DeepSeek tests, add DEEPSEEK_API_KEY only to this file;
# document text will be sent to an external service. Use synthetic/non-confidential
# data and leave the variable empty for private mode.

uv sync                  # installs dependencies and creates the .venv
uv run python -m uvicorn app.main:app --reload
```

The API is available at `http://localhost:8000` and interactive documentation at
`http://localhost:8000/docs`.

**Startup fails if a required variable is missing.** This is intentional: an
incomplete configuration that starts is worse than one that refuses to start,
because the failure would appear in production rather than development.

### The two `.env` files and Supabase configuration

There are **three** places where keys live, and they are easy to confuse:

| File | Purpose | Committed |
|---|---|---|
| `backend/.env` | API: Supabase URL and keys | **No.** It is in `.gitignore` |
| `frontend/.env` | Browser: URL and publishable key | **No** |
| `supabase/` (CLI) | Local database started by the CLI | Code yes; keys no |

`DEEPSEEK_API_KEY` is optional and is only read by the backend. If you run the API with
`uvicorn`, configure it in `backend/.env`; if you use Docker Compose, configure it in the
root `.env`. Never put it in `frontend/.env` or a `VITE_*` variable.

**Supabase does not use its own `.env`: the Supabase CLI manages its configuration.** The
local stack (`supabase start`) has its own keys, which are shown in the command output:

```
supabase start
# API URL: http://127.0.0.1:54321
# Publishable key: sb_publishable_...
# Secret key: sb_secret_...
```

`backend/.env` points to **that** local API during local development:

```
SUPABASE_URL=http://127.0.0.1:54321
SUPABASE_ANON_KEY=sb_publishable_...        # the key printed by `supabase start`
SUPABASE_SERVICE_ROLE_KEY=sb_secret_...      # the key printed by `supabase start`
```

HU-06 uploads from the browser using the native Supabase Storage SDK and the session JWT;
RLS authorizes the bucket, so there is no temporary upload URL or S3 configuration. Downloads
still use a one-hour signed URL. The S3-compatible adapter and its optional variables are
retained only for a future alternative; do not enable administrative S3 credentials in the
HU-06 flow.

### `SUPABASE_JWT_ISSUER`: the connection URL and public URL are different

Supabase issues tokens at `{PUBLIC_URL}/auth/v1`, and the backend verifies that the
token came from there. **The project's public URL is not always the same as its
connection URL**, and they differ locally when the backend runs in Docker:

| | Connection URL (`SUPABASE_URL`) | Public URL (the issuer in the token) |
|---|---|---|
| Backend on the host | `http://127.0.0.1:54321` | `http://127.0.0.1:54321` |
| Backend in Docker | `http://host.docker.internal:54321` | `http://127.0.0.1:54321` |
| In the cloud | `https://<ref>.supabase.co` | `https://<ref>.supabase.co` |

The token is issued by **the browser**, and the browser does not know `host.docker.internal`.
If the backend expects its own connection URL as the issuer, **every valid token is
rejected** with `InvalidIssuerError`, and login fails with 401.

Therefore, the issuer can be configured separately:

```
SUPABASE_JWT_ISSUER=http://127.0.0.1:54321/auth/v1
```

If unset, it is derived from `SUPABASE_URL`, which is correct when both match (in the
cloud). The backend compose file sets it to the value above.

When working against the **cloud project**, replace both keys with the values from
the Supabase dashboard (`Project Settings -> API`), and change the URL to
`https://<project-ref>.supabase.co`.

**Do NOT:** put cloud keys in a committed file, or copy the cloud `.env` over the local
stack's file without warning. These are separate environments with separate datasets.

> **Naming.** Supabase renamed the `anon key` to **publishable key**. The dashboard
> shows `sb_publishable_...` and `sb_secret_...`. The project names them
> `SUPABASE_ANON_KEY` and `SUPABASE_SERVICE_ROLE_KEY` because the Python SDK uses
> those names, and because "anon" still appears in older documentation.
> `sb_publishable_` belongs in the frontend; `sb_secret_` **never does**.

> **The local stack's keys and the cloud keys are different**, even if their
> names look similar. The local stack generates its keys at startup; the cloud keys
> are in the dashboard. An `.env` with cloud keys pointing to
> `http://127.0.0.1:54321` will not work, and neither will the reverse.

> **The difference between the two cloud keys.** The `anon` key (now `publishable`)
> is sent to the browser and applies RLS policies: RLS is what protects the data. The
> `service_role` bypasses RLS, so it **never** belongs in the browser or a frontend
> `.env`. The backend uses it only in the administration adapter (ADR-13).

### Backend verification commands

```bash
uv run pytest              # full suite
uv run pytest -m unit      # unit tests only, no database
uv run ruff check .        # lint
uv run ruff format .       # format
uv run mypy app            # types
uv run lint-imports        # hexagonal boundary contracts
```

`lint-imports` verifies the invariant: `domain/` imports nothing from
`application/`, `adapters/`, or any framework. A violation breaks continuous
integration before it breaks review.

---

## 3. Frontend

```bash
cd frontend

cp .env.example .env      # Use the same values as the backend.

npm install --legacy-peer-deps
npm run dev
```

The application is available at `http://localhost:5173`.

It can also run in Docker with two profiles: `dev` (Vite with hot reload) and `prod`
(the production bundle, served by nginx). See section 6.2.

### Why `--legacy-peer-deps`

`openapi-typescript` declares `peer typescript: ^5.x`, while the project uses
**TypeScript 6.0.3** (ADR-28: TypeScript 7 does not expose the JavaScript API required by
`vue-tsc` and `typescript-eslint`). No version of `openapi-typescript` supports TypeScript 6 yet.

The tool only generates a type file from OpenAPI; it does not participate in the build
or tests. The `override` in `package.json` pins the project's version, and the flag
accepts the declared incompatibility. Once `openapi-typescript` supports TypeScript 6,
remove the flag and the `override`.

### Verification commands

```bash
npm run typecheck   # vue-tsc on the .vue files
npm run build       # typecheck + production build
npm run test        # vitest
npm run lint        # eslint
npm run api:types   # regenerates src/api/types.ts from the backend OpenAPI
```

**A build does not validate tests.** `npm run build` compiles production
sources; tests run separately.

### `npm run api:types` does not work yet

The script generates `src/api/types.ts` from the backend OpenAPI:

```
npm run api:types    # reads backend/tests/contract/openapi.json
```

That file **does not exist yet**: the OpenAPI snapshot is generated when the first
endpoint exists. Until then, the command fails as expected. This is not a configuration
error.

The generated file is intentionally committed: a contract change appears in the diff
instead of surfacing only at build time.

---

## 4. Local database

```bash
supabase start          # Postgres + Auth + PostgREST + Storage locally
supabase db reset       # applies migrations from supabase/migrations/
```

Development email is not sent to the internet: Supabase captures it in Mailpit. The web
inbox is at `http://127.0.0.1:54324`; local SMTP is published on `127.0.0.1:54325`.
The API container uses `host.docker.internal:54325` to reach the host SMTP service from
Docker. If these ports change in `supabase/config.toml`, restart the local stack and keep
`EMAIL_SMTP_PORT` in `docker-compose.yml` synchronized.

Migrations are **plain SQL** in `supabase/migrations/` and are applied by the Supabase
CLI. There is no Alembic or `alembic_version` table (ADR-32). Never edit the schema
manually: each change is a new migration.

Current migrations:

| File | Result |
|---|---|
| `001_initial_schema.sql` | The 16 tables, their indexes, and foreign keys |
| `002_row_level_security.sql` | RLS enabled on all 17 tables, and helper functions in the `security` schema (ADR-35) |
| `004_bucket_and_storage.sql` | The private `documents` bucket and policies on `storage.objects` |
| `005_rpc_functions.sql` | Atomicity functions: `save_analysis`, `record_activity`, `update_job`, `my_permissions`, `revoke_session` |
| `006_supabase_advisor.sql` | Official advisor fixes: an index on each FK, `(select auth.uid())` in policies, and consolidated policies |
| `007_policies_by_operation.sql` | Each `for all` policy split into `for insert`, `for update`, and `for delete` |
| `008_restrict_functions_from_anon.sql` | RPC functions removed from the `anon` role's reach, and `FORCE ROW LEVEL SECURITY` on all 17 tables |
| `009_revoke_functions_from_public.sql` | `EXECUTE` revoked from `public` on helper functions and the five RPCs, and `USAGE` revoked from `public` on the `security` schema |
| `010_rpc_functions_in_public.sql` | The five business RPCs return to `public` with a closed ACL (ADR-37): `EXECUTE` only for `authenticated` |
| `011_lock_security_schema_to_anon.sql` | `USAGE` and `EXECUTE` explicitly revoked from `anon` on the `security` schema and its nine helper functions |

In addition, `supabase/seed.sql` seeds the **generic v1 template** (a system template,
visible to everyone). It does not seed users or organizations: the bootstrap script creates
the first administrator.

> `supabase db reset` **deletes** the local database data. This is expected: it rebuilds
> the schema from scratch.

> **The Supabase advisor.** `supabase db advisors` checks the database using the same
> rules as the platform. It verifies that what is written here meets Supabase's expectations,
> not just the project's:
>
> ```bash
> supabase db advisors --type all --level info
> ```
>
> The first pass found 56 issues (37 `auth_rls_initplan`, 16
> `unindexed_foreign_keys`, 14 `unused_index`, 7
> `multiple_permissive_policies`). Migrations 006 and 007 fix these. 29 INFO-level findings
> remain: indexes the advisor does not see being used because the database is empty and the
> query planner has no data to decide. None are removed for that reason.

> **The `security` schema.** RLS policies cannot query one another: the `documents`
> policy calls `shared_documents`, which queries `documents` again, and Postgres aborts
> with "infinite recursion detected." That is why helper functions live in the `security`
> schema and read with `set row_security = off`. Details are in section 5.2 of
> `ARCHITECTURE.md` and ADR-35. **When adding a policy, do not write an `exists` query against
> another table with RLS: use a function from `security`.**

The `.env` variables for the local database:

```
SUPABASE_URL=http://127.0.0.1:54321
SUPABASE_ANON_KEY=<the one printed by `supabase start`>
SUPABASE_SERVICE_ROLE_KEY=<the one printed by `supabase start`>
DATABASE_URL=postgresql://postgres:postgres@localhost:54322/postgres
```

### What changes in the cloud Supabase project

The local database has development settings that are **not** replicated as-is:

| Setting | Local | Cloud | Why |
|---|---|---|---|
| Email confirmation | `enable_confirmations = false` | **Enabled** | Locally, email is read from the log (`inbucket`). In the cloud, it arrives in the real inbox |
| Signup confirmation email | No | **Yes** | It is the only proof that the address exists |
| Accounts created by the app | Email confirmed | Email confirmed | `[DECIDED]` in HU-03 §5: `email_confirm = true` |

> **Email is always confirmed for accounts created by the app**, locally and in the
> cloud. The temporary credential is sent with the confirmation. Without confirmation,
> `signInWithPassword` responds "Email not confirmed" and the user cannot sign in.

The service key (`service_role`) never goes in the frontend: it is only present in the
backend environment variables.

---

## 5. The first administrator

The project starts without users. The first admin is created with the bootstrap script,
which is **idempotent**: if the email already exists, it neither fails nor creates a duplicate.

```bash
cd backend
uv run python -m scripts.bootstrap_admin --email admin@example.com --organization "<name>"
```

The script uses the service key: together with the user-administration adapter, it is the
only place in the backend allowed to use `service_role`.

What it does, in order:

1. Creates the user in Supabase Auth with email already confirmed.
2. Registers the profile with the `admin` role and `must_change_password = true`.
3. Creates the organization, or reuses it if one with that name already exists.
4. Registers membership: `organization_members` with the `admin` role.

Step 4 cannot be skipped. Isolation is resolved through memberships (ADR-33): without
that row, the administrator belongs to no organization and cannot see anything.

It is **idempotent**: if the email already exists, it updates the user instead of duplicating it.
Verified against the local stack on 2026-11-28.

> **Administration API detail.** The Supabase API does **not** filter users by email:
> `GET /auth/v1/admin/users?filter=email.eq....` returns an empty list even when the user
> exists. The script lists the pages and filters on the client. This is not obvious: it was
> discovered through an `email_exists` error on the second run.

To set the password manually (for example, in an automated test):

```bash
uv run python -m scripts.bootstrap_admin \
     --email admin@example.com \
     --organization "<name>" \
     --password "<key>"
```

Without `--password`, a 20-character temporary password is generated and printed
at the end of execution.

### 7.2 Test users for manual verification

To walk through the application manually, users for each role are needed. The
`backend/scripts/seed_users.py` script seeds them:

```bash
cd backend
uv run python -m scripts.seed_users
uv run python -m scripts.seed_users --password "a-strong-password"
```

What it creates:

| Email | Role | What happens on sign-in |
|---|---|---|
| `administrator@example.test` | Administrator (`admin`) | Can access all permissions granted to the role |
| `analyst@example.test` | Analyst (`analyst`) | Can access the permissions granted to the role |
| `auditor@example.test` | Auditor (`auditor`) | Read-only access |
| `no-profile@example.test` | **No profile** | The API returns `403` with the profile-missing error code |
| `inactive@example.test` | Inactive profile | The API returns `403` because the account is inactive |
| `blocked@example.test` | Blocked in Supabase Auth | Sign-in is rejected before the request reaches the API |

Roles are **read from the matrix** (`public.roles`), not hard-coded in the script:
if the matrix changes, the seeder seeds whatever is present.

The "anonymous" user is the SP-07 case: they sign in to Supabase Auth, but the backend
does not recognize them because they have no row in `profiles`. The "inactive" user is
the other error path: the account exists, but `active = false`, so the permission resolver
treats them as having no permissions.

It is **idempotent**: it can be run again and leaves users in the same state, with the
specified password. Users are created through the Supabase **administration API**
(`service_role`), never with an `insert` into `auth.users`: for the same reason
`supabase/seed.sql` does not include users.

### Reuse local test accounts without resetting passwords

For manual validation, reuse the appropriate test account from the table above. Use the
administrator account for end-to-end checks and the analyst or auditor account when
verifying role restrictions. Use these accounts only with the local Supabase instance.

Store passwords in a password manager entry labeled **Risk-app — local test accounts**.
This guide records account identifiers and roles only. Do not put current passwords in
Markdown, task notes, pull requests, or chat. If the saved password is missing or no
longer works, verify that the target is local, follow the test-user seeding procedure
above, and update the password manager entry. The seeder can reset existing test
accounts, so do not rerun it just to look up a password.

### Demo data for the risk portfolio

The dashboard is empty until an analysis with findings exists. To walk through
HU-13 without running the LLM, a local seeder transcribes the six findings from the
synthetic reference report:

```powershell
cd backend
uv run python -m scripts.seed_synthetic_portfolio --simulate
uv run python -m scripts.seed_synthetic_portfolio --email administrator@example.test
```

By default, it uses `docs/synthetic/Synthetic_Vulnerability_Assessment.pdf` and the
`administrator@example.test` profile; both can be changed with `--pdf` and `--email`. The profile must
exist, be active, and belong to an organization. The seeder creates a completed document,
archives a copy in the local bucket, and adds its analysis, chunks, and risks
C.1-C.6. It is repeatable: it uses deterministic identifiers and does not replace status,
responsible person, dates, decision, notes, or management history.

> **For local verification only.** The script rejects targets other than the local Supabase
> instance on port 54321. It does not run an LLM: title, description, score, severity,
> recommendation, and citations are transcribed from the PDF. `confidence` remains null because
> the document does not provide it. The PDF itself marks all findings and their scale as synthetic;
> they are not real risks or an approved methodology. The seeder creates an inactive template
> and writes the fixture directly: it does not validate the ETL/LLM pipeline.

---

## 6. Docker

The backend `Dockerfile` serves two purposes (ADR-07, section 9.1 of `ARCHITECTURE.md`):

1. **Reproducible local environment**, identical to production, without requiring the
   developer to have Python 3.14.10 and dependencies installed correctly.
2. **A ready path to a private server.** If hosted mode (the ETL worker with an LLM) is
   added later, the image already exists and has been tested.

> **Vercel does not run this Dockerfile in production.** Vercel's Python runtime
> builds from source. V1 production uses Vercel + Supabase.

### 6.1 Backend only

```bash
cd backend
docker build -t risk-app-backend .
docker run --rm -p 8000:8000 \
    -e SUPABASE_URL=http://127.0.0.1:54321 \
    -e SUPABASE_ANON_KEY=<key> \
    -e SUPABASE_SERVICE_ROLE_KEY=<key> \
    -e CORS_ORIGINS=http://localhost:5173 \
    risk-app-backend
```

The container starts as user `riskapp` (uid 1001), not `root`, and its
`HEALTHCHECK` queries `/health`. To view the status:

```bash
docker inspect risk-app-backend --format '{{.State.Health.Status}}'
```

### 6.2 Full environment

`docker compose up -d` starts Supabase (Postgres, Auth, Storage, PostgREST) and the
backend. The frontend is served with `npm run dev`, which hot-reloads.

**The frontend can also run in Docker**, with two mutually exclusive profiles (both
use port 5173):

```bash
docker compose --profile dev up -d     # Vite with hot reload
docker compose --profile prod up -d    # production bundle served by nginx
```

The `prod` profile is suitable for verification before release: it serves
**exactly the bundle deployed to Vercel**, with `VITE_` variables baked in at build time.
The `dev` profile is for working inside the container.

`VITE_` variables are read **at build time**, not at startup. If you change one, rebuild
the image:

```bash
docker compose --profile prod build --no-cache
```

What Compose does **not** do: apply migrations. Apply them with the CLI, the project's
only migration tool (ADR-32):

```bash
supabase db reset          # rebuilds the schema from scratch
supabase db push --local   # applies only new migrations
```

### 6.3 Image optimizations

| Decision | Why |
|---|---|
| Multi-stage | The final stage excludes the compiler and headers required by `uv` |
| `uv` omitted from the final stage | It weighs 43.8 MB and is unused at runtime |
| Clear the `uv` cache after installation | Otherwise, the image contains two copies of downloaded files |
| Layers ordered by change frequency | `pyproject.toml` changes infrequently; `app/` changes daily |
| One-time `COPY --chown` | Avoids a recursive `chown` afterward |
| `.dockerignore` | Without it, `.venv` and `.env` are included in the build context |

Result: **337 MB**. The `.venv` weighs 124 MB, and nearly all of it is transitive dependencies of the
Supabase (`opentelemetry`, `sentry_sdk`, `google`, `rich`, `pygments`, `uvloop`,
`cryptography`). Removing it would require trimming the SDK, a direct dependency
(ADR-05): reducing size must not cost functionality.

### 6.4 `uv.lock` is required in the image

`uv sync --frozen` refuses to install without the lockfile. Without `uv.lock` in the
image, the build would resolve dependencies at that time, and builds on different days
could install different versions. That is why the `Dockerfile` copies both `pyproject.toml`
**and** `uv.lock`.

---

## 7. The cloud project

The cloud project is used for deployment. **The Supabase CLI manages its own
configuration**: it has no `.env`; it uses a link.

### 7.1 The four required items

There are four, and they are easy to confuse, so keep them distinct:

| Item | Where to find it | Purpose |
|---|---|---|
| **Project ref** | `Project Settings -> General -> Reference ID`. It appears in the dashboard URL | Identifies the project |
| **Publishable key** | `Project Settings -> API Keys` | Browser app |
| **Secret key** | `Project Settings -> API Keys` | Backend |
| **Access token** | `Account Preferences -> Access Tokens` | **CLI** |

The first three belong to the **project**. The access token belongs to the **account**
and is unrelated to them: it authorizes the CLI to communicate with the platform.

> **The access token is not the secret key.** They are different things, found in different
> places in the dashboard, with different purposes. Confusing them is the most common error
> when linking a project: the application uses the `secret key`; the CLI uses the access token.

The **project ref** is visible in the dashboard URL: `supabase.com/dashboard/project/<ref>/...`.

### 7.1.1 Access token and required permissions

CLI 3.4.0 uses **permission-scoped tokens** (`sbp_...`), not the full account token used
previously. Generate one in `Account Preferences -> Access Tokens`; it can be limited to
what the project needs:

| Command | Required permission |
|---|---|
| `supabase link` | `project_admin_read` (required), `projects_read`, `database_pooling_config_read` |
| `supabase db push` | `database_write` (required), `projects_read` |

The default account token includes them all. A scoped token with those permissions also works.

### 7.1.2 Database password

`supabase db push` prompts for it because it connects to Postgres to apply migrations. If
the project does not have one yet, set it in `Project Settings -> Database -> Postgres`; the
dashboard displays it only once.

### 7.2 Link the project

```bash
supabase login                              # prompts for the access token, or:
$env:SUPABASE_ACCESS_TOKEN = "<token>"      # in PowerShell

supabase link --project-ref <project-ref>
```

The link stores the reference in `supabase/.temp/`, which is in `.gitignore`. From then on,
`supabase db push` and `supabase db advisors` target the project without repeating
`--project-ref`.

### 7.3 Apply the schema

```bash
supabase db push --remote --password "<postgres password>" --yes
```

This applies **the same SQL** from `supabase/migrations/` that was validated locally.
There is no conversion: the same file applied locally with `db reset` is applied here.
That is why the Gate 1 item for `supabase db push` remains open.

> **The Postgres password is not the app administrator's password.** They are different:
> the Postgres password opens the connection for applying migrations, while the administrator's
> password is used to sign in to the application. The CLI prompts for it on every `db push`
> unless you pass it with `--password`.

### 7.4 Configure the backend

Update the `backend/.env` variables to those for the cloud project:

```
SUPABASE_URL=https://<project-ref>.supabase.co
SUPABASE_ANON_KEY=<publishable key from the dashboard>
SUPABASE_SERVICE_ROLE_KEY=<secret key from the dashboard>
```

You do not need to enable Storage's S3 configuration for HU-06. Upload uses the native
browser SDK. The `SUPABASE_S3_*` variables are optional and reserved for enabling the
retained adapter in the future. Do not configure the administrative credentials generated
by Storage for the current flow.

The `frontend/.env` contains the URL and **publishable** key:

```
VITE_SUPABASE_URL=https://<project-ref>.supabase.co
VITE_SUPABASE_PUBLISHABLE_KEY=<publishable key from the dashboard>
```

> **The prefix is `VITE_`, not `NEXT_PUBLIC_`.** The bundler, not Supabase, chooses the
> prefix. This project uses Vite, which only exposes variables starting with `VITE_` to the
> browser. With `NEXT_PUBLIC_` (used by Next.js), the variable reaches the browser as
> `undefined`: **the build does not fail**; the error appears in the browser console in
> production. The frontend `.env.example` warns about this, and a test
> (`frontend/src/env.spec.ts`) fails the build if the variables are not exposed.

> **The backend variable has a different name by design.** It is called
> `SUPABASE_ANON_KEY` there because that is the name used by the Python SDK. The **value**
> is the same: the publishable key. Only the name differs, to avoid confusing the backend
> and frontend: the backend has two keys, and one must never reach the browser.

> **The secret key never reaches the browser.** It is only in the backend, where it is used
> only by the administration adapter (ADR-13).

### 7.5 Create the first administrator

Once the project is linked, run the bootstrap against the cloud:

```bash
cd backend
uv run python -m scripts.bootstrap_admin \
    --email admin@example.com \
     --organization "<organization-name>"
```

The script prints the temporary password if one is not provided.

### 7.6 Verify the linked project

```bash
supabase db advisors --remote --type all --level warn
```

This is the same advisor run locally, but against the cloud project. If it reports no WARN
or ERROR findings, the deployed schema meets the same criteria as the validated schema.

> **There is no ERROR finding, and the remaining WARN findings are intentional or
> pre-existing.** Verified against project `risk-app` on 2026-12-06, after
> migration `043`:
>
> - The advisor reported one ERROR until migration `043` corrected `public.health`,
>   which ran with the privileges of its owner. The view now reads with the
>   privileges of the querying role (ADR-86).
> - `authenticated_security_definer_function_executable` (27): the business RPC functions
>   (`save_analysis`, `record_activity`, `update_job`,
>   `my_permissions`, `revoke_session` and the RPCs added later) are `security definer`
>   functions in `public`, and
>   `authenticated` must be able to call them: they provide the pipeline's write path and
>   the user's permission-read path (ADR-37). The linter's own remediation says to move them
>   outside the exposed schema **only if signed-in users should not be able to call them**.
> - `multiple_permissive_policies` (6): `risks`, `risk_history`, `risk_responses`,
>   `pentest_followups`, `pentest_followup_risks` and `pentest_responses` keep a read
>   policy and a `for all ... using (false)` policy that denies the direct write. The two
>   are permissive, so the linter sees two SELECT policies for `authenticated`. The rows
>   visible to a signed-in user are the same either way; splitting the `for all` policy
>   into one policy per command would silence the finding.
> - `auth_leaked_password_protection` (1): this is a Supabase Auth option
>   (HaveIBeenPwned), enabled in the dashboard. It is not part of the schema.

### 7.7 The deployed project

Verified against the `risk-app` project on 2026-11-28:

| Item | Value |
|---|---|
| Project ref | `tygzjraxknlwyllkabid` |
| URL | `https://tygzjraxknlwyllkabid.supabase.co` |
| Applied migrations | 11 (`001` through `011`), as of 2026-11-28 |
| Tables with RLS | 17, all with `FORCE ROW LEVEL SECURITY` |
| Policies | 49 |
| Permissions | 14, across 3 roles |
| Templates | 1 (the generic v1 template) |
| Administrator | `admin@example.com`, `admin` role, "Initial team" organization |

### 7.8 Current deployment status (2026-11-30)

The updated steps for resuming deployment, preparing Vercel, cleaning the cloud after
verifying a backup, and resetting the local environment are in
[`DEMO-DEPLOYMENT-PLAN.md`](DEMO-DEPLOYMENT-PLAN.md). Follow them in order; do not run the
remote reset until a recoverable backup has been confirmed.

The remote check on 2026-11-30 confirmed that `001`–`011` were applied; `012`–`027` and
`029`–`038` remain pending. The current `main` branch reaches `038` (**26 later migrations**,
with no `028` migration). Check the status again before operating. Migration `038` and its
integration test still require local validation before applying remote changes.
Deployment is not just uploading code: it means **bringing the cloud schema to the same state as the local schema**.

**Order matters: schema first, code second.** Otherwise, the new frontend would use a database
without the risk-management tables.

| # | Step | Command | Verification |
|---|---|---|---|
| 1 | Prepare Vercel | See `DEMO-DEPLOYMENT-PLAN.md` | `risk-app/risk-app` project created, connected to GitHub, with `backend` as root |
| 2 | Verify backup and target | See `DEMO-DEPLOYMENT-PLAN.md` | Recoverable backup confirmed; `risk-app` project |
| 3 | Reset/recreate schema | `supabase db reset --remote` | Only after the backup; verify the target and confirm interactively |
| 4 | Review schema | `supabase db advisors --remote --type all --level warn` | Compare against known WARN findings in 7.6 and investigate any new ones |
| 5 | Create first administrator | `cd backend && uv run python -m scripts.bootstrap_admin --email <email> --organization "<name>"` | Prints the temporary password |
| 6 | Set Vercel variables | Project dashboard, under Production, Preview, and Development | List in 7.8.1 |
| 7 | Deploy | `npx vercel --prod` (or the dashboard) | `/health` returns 200 |
| 8 | Verify | `curl.exe -i https://<domain>/health` and `curl.exe -i https://<domain>/api/v1/auth/me` | 200 and 401 without a session |
| 9 | Reset local Docker | See `DEMO-DEPLOYMENT-PLAN.md` | Local Supabase, email, and Storage are clean |

#### 7.8.1 Vercel variables

The backend starts with **three required variables** (the rest have defaults):
`SUPABASE_URL`, `SUPABASE_ANON_KEY`, and `SUPABASE_SERVICE_ROLE_KEY`. In production, also
set these two because their defaults are not usable:

- `CORS_ORIGINS`: defaults to an empty list. Without it, the browser **cannot** call the API
  from the Vercel domain: the error appears in the browser console, not during the build.
- `EMAIL_FROM`: defaults to `risk-app@localhost`, so credential emails would use a
  nonexistent sender.

Frontend variables do **not** belong in the backend: their prefix is `VITE_` (7.4).

| Where | Variables |
|---|---|
| Backend | `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `CORS_ORIGINS`, `EMAIL_FROM` |
| Frontend | `VITE_SUPABASE_URL`, `VITE_SUPABASE_PUBLISHABLE_KEY`, `VITE_API_BASE_URL` |

#### 7.8.2 What has been verified (2026-11-30)

- The local frontend build passes with `npm --prefix frontend ci --legacy-peer-deps` and
  `npm --prefix frontend run build`; the script copies the bundle to `backend/dist`.
- The Vercel project `risk-app/risk-app` is connected to `JOspitia/risk-app`, uses `main` as
  its production branch, and has `backend` configured as its root, with external file inclusion.
- The five required Supabase variables are set in Production; their values are not printed or
  documented here. `CORS_ORIGINS` and `VITE_API_BASE_URL` are set to the production origin
  `https://risk-app-beta.vercel.app`; `EMAIL_FROM` and the SMTP variables still await final values.
  The domain `risk-app.vercel.app` belongs to a different project and must not be used.
- Verified on 2026-12-03 against the production alias: the preflight and the request return
  `Access-Control-Allow-Origin: https://risk-app-beta.vercel.app`, and `/api/v1/auth/me` without a
  session returns `401`. In production `backend/vercel.json` rewrites `/health` to `index.html`, so it
  answers `200` with the application shell, not with the API health payload. The remote Supabase
  history matches the local one through `041`.
- The native build `npx vercel build --prod` remains unverified: on Windows it failed to
  create symlinks in the CLI cache (`EPERM`).
- The backend is **stateless**, and its main path **does not open a TCP connection to Postgres**:
  it uses PostgREST and RPC (Gate 11).
- **No endpoint accepts the PDF**: the browser uploads it directly to Storage, and the API only
  receives metadata and results. No request body exceeds 4.5 MB (Gate 11).
- Deployment variables are **not** in a versioned file: they are set in the dashboard
  (Gate 11).

#### 7.8.3 What remains

Validate migration `038` and its integration test locally; confirm a recoverable backup;
complete the three pending variables; rebuild and review remote Supabase; deploy and run smoke
tests. The order and commands are in `DEMO-DEPLOYMENT-PLAN.md`.


Checks performed against that project:

- `POST /rest/v1/rpc/my_permissions` without a token -> `401` `42501 permission denied`.
- The same call with the administrator's JWT -> `200` with the 14 `admin` permissions.
- `GET /rest/v1/profiles` without a token -> `200` with 0 rows; with a token -> 1 row.
- `POST /rest/v1/rpc/revoke_session` for another user's session -> `403` `42501`.

---

## 8. Work sequence

The project is incremental, and each layer builds on the previous one:

| # | Work block | Status | Gates covered |
|---|---|---|---|
| 1 | **Skeleton**: structure, configuration, dependencies | **Done** | Gate 14 |
| 2 | **Migration**: schema, RLS, permission matrix, and bucket against an empty database | **Done** | Gate 1, 2, 3.1, 3.4 |
| 3 | **Contracts**: envelope, status codes, pagination, and OpenAPI | Pending | Gate 5, 9 |
| 4 | **Adapters**: Supabase, storage, email | Pending | Gate 3, 4 |
| 5 | **Use cases**: permissions, transactions, auditing | Pending | Gate 3.1, 3.2, 4 |
| 6 | **Frontend**: session, documents, engine, browser pipeline | Pending | Gate 7 |
| 7 | **Tests**: unit, integration against real Supabase, and contract tests | In progress | Gate 8 |
| 8 | **Phase 2**: risk lifecycle, export, and email | **Deferred** | Gate 13 |

The v1 pipeline runs **in the browser**: the backend persists validated results and does not
run the model (ADR-06).

### What is phase 2?

V1 delivers the **analysis**: it extracts, consolidates, and persists. Phase 2 makes the
result **manageable**: status, owner, target date, acceptance decision, and history.

It is **deferred**, not discarded, and the groundwork is already done: the result contract
(`docs/ANALYSIS-RESULT-CONTRACT.md`) defines each risk's shape with our wrapper and
template content. What remains is the **customer's decision** on whether results are managed
or are query-only (**PP-15**).

Everything that phase needs is documented in **Gate 13** of `CHECKLIST.md`: the data model,
business rules, integration with existing work, export, and email. Its business rules come
from analysis of the reference prototype (`docs/VULNERABILITY-TRACKER-REFERENCE-ANALYSIS.md`).
