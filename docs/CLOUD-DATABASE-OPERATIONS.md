# Cloud Database Operations Runbook

This runbook is the standing procedure for **every** request that touches the
cloud (remote) Supabase database of `risk-app`: inspecting it, repairing data,
re-seeding, or resetting it. It applies to the agent and to any person
operating the project. Follow it in order; do not skip a gate.

The cloud database is production. A wrong statement here deletes real rows that
cannot be recovered from the repository.

Related documents: [`docs/DEMO-DEPLOYMENT-PLAN.md`](DEMO-DEPLOYMENT-PLAN.md)
(target, backup, reset, seeders), [`docs/STARTUP.md`](STARTUP.md) (local
environment), [`docs/ARCHITECTURE.md`](ARCHITECTURE.md) (ADRs),
[`AGENTS.md`](../AGENTS.md) (non-negotiable rules).

---

## 1. Standing rules

These rules never depend on the urgency of a request.

1. **Read before write.** Establish what the cloud actually contains before
   proposing any change. Never assume the database is empty because the request
   says so.
2. **The remote target must be verified in the same session** as the operation.
   A linked project from an earlier session is not proof.
3. **Never print or store secrets.** Do not echo `.env` values, do not print
   `service_role`, do not dump `supabase status`, and do not paste credentials
   in chat, commits, or shell history.
4. **The Postgres password is not an application key.** It is entered only when
   the CLI prompts for it. The Supabase access token and the application keys do
   not authorize database writes.
5. **No `--yes` on a destructive command.** Read the target and the summary the
   CLI prints, then confirm.
6. **A reset is not a cleanup of everything.** Auth users and Storage objects
   survive a schema reset and must be inventoried separately.
7. **Do not bypass protections.** `backend/scripts/seed_synthetic_portfolio.py`
   refuses to run against the cloud on purpose; that protection stays.
8. **Restore the local environment** after any operation that borrowed cloud
   credentials: revert `backend/.env`, delete temporary files, and leave the
   local containers in a known state.
9. **All project content stays in English** (AGENTS.md 2.4), including this
   runbook and any command comment added while operating.

---

## 2. Classify the request first

| Request | Path | Minimum gates |
|---|---|---|
| "What is in the cloud?" | Read-only reconnaissance (section 4) | Target verified |
| "Fix the sample templates" | Repair path (section 7) | Target verified, production `service_role` supplied, `--dry-run` reviewed |
| "Load the seeders again" | Seed path (section 7) | Target verified, production `service_role` supplied, organization identified |
| "Reset / reinitialize the database" | Destructive path (sections 5, 6, 7) | Target verified, backup gate, explicit data-loss acceptance, Postgres password at the prompt |

If the request mixes paths, run them in the order of the table and stop at the
first gate that fails.

---

## 3. Phase 0: confirm target and authority

Run from the repository root, in PowerShell 5.1 (no `&&`; use forward slashes in
paths):

```powershell
supabase --version
supabase projects list
```

Expected: CLI `3.4.0` or newer, and the linked project is `risk-app` with
reference id `tygzjraxknlwyllkabid`, organization `npwcbkypjnfijwzevvkw`,
region West US (Oregon).

Stop if the reference id, the organization, or the project name differs. Do not
"fix" a mismatch by relinking; report it.

Also confirm in the same turn:

- The user authorized this class of operation. A previous authorization does
  not carry over to a new destructive request.
- Whether the operation is read-only, write, or destructive. Destructive
  operations need explicit acceptance of what will be lost (sections 6 and 7).

---

## 4. Phase 1: read-only reconnaissance

Always start here, even for a request that sounds trivial.

```powershell
supabase migration list --remote
```

Compare the remote history with `supabase/migrations/*.sql`. As of 2026-12-08
the remote history is synchronized through `047` and there is no migration
`028`. Do not continue if the histories differ from what the repository
expects.

`supabase db push` targets the **local** stack unless `--remote` is passed. A
push without the flag prints `Target: local stack (127.0.0.1:54322)` and
reports that the local database is up to date, so it changes nothing in the
cloud. Read the `Target:` line the CLI prints before confirming any push.

### 4.1 Row counts without the `service_role` key

The CLI keeps database access for the linked project, so it can report table
statistics remotely without any application key:

```powershell
supabase inspect db table-stats --remote
```

It prints table sizes and **estimated** row counts, never row contents. This is
the fastest check of whether the cloud is empty, and it must run before any
destructive proposal. An estimate of `0` means empty; any other value is data
that a reset would delete.

What this does not give: the values inside the rows. The `anon` key is filtered
by RLS, and `npx vercel env pull` returns `[SENSITIVE]` instead of
`SUPABASE_SERVICE_ROLE_KEY`. Do not attempt to work around either, and do not
use the CLI's database access as a substitute for the project scripts: the
scripts write through PostgREST with the `service_role` key.

If the request depends on row values, stop and ask for the credential described
in section 5 instead of guessing.

### 4.2 Storage usage audit (read-only)

The storage quota of a project is 1 GB, and the demo fills it with archived
PDFs. The audit command lists the buckets, their objects, and their total
size, and it **fails** when the usage reaches the quota, so it can run before a
demo:

```powershell
uv --directory backend run python -m scripts.audit_storage_usage
```

It is read-only: it lists and reads, and it never writes, moves, or deletes an
object. The credentials come from the environment or from the authenticated CLI
session (section 5.1), and they are never printed. Pass `--url` to audit
another project and `--quota-bytes` to change the threshold.

### 4.3 Orphaned response objects (read-only by default)

A report carries PDF responses in the `responses` bucket. The deletion of a
report removes its objects and its rows (ADR-57), but the objects that were
left behind **before** that flow existed are still there: the rows cascaded
and the files stayed. No user can remove them, because the policy of the
bucket asks for a document that is not deleted, and their document is a
tombstone.

The command finds them and, only with `--apply`, removes them:

```powershell
# Report only. It exits with 1 when there are orphans.
uv --directory backend run python -m scripts.cleanup_orphan_responses

# Remove them. The service role is the only credential that can delete an
# object of a deleted document.
uv --directory backend run python -m scripts.cleanup_orphan_responses --apply
```

An object is an orphan when no row of `risk_responses` or `pentest_responses`
points at it, or when its document is already deleted. Run the report first
and read the list before applying it: `--apply` removes stored objects, and
that is not reversible (the files are hard-deleted, with no version and no
trash). The credentials come from the environment or from the authenticated
CLI session (section 5.1), and they are never printed. Pass `--url` to inspect
another project.

---

## 5. Phase 2: credentials

| Need | Credential | Who provides it | How it is used |
|---|---|---|---|
| `supabase migration list --remote`, `supabase db reset --remote` | Postgres password | The user at the CLI prompt, or the CLI's cached access | Typed when prompted; never in a command line or a file |
| Reading or writing rows with the project scripts | Production `service_role` key and `SUPABASE_URL` | The user, or the authenticated CLI session (section 5.1) | Process environment variables for a single run |
| Signed-in application behavior | A production user session | The user | Through the interface, not through scripts |

### 5.1 The `service_role` key from the authenticated CLI session

When the CLI is signed in and the project is linked, the keys can be read
without the user pasting anything:

```powershell
supabase projects api-keys --reveal --output-format json
```

The command prints the full keys, so capture the output into a variable and
**never print it**. Select the entry whose `name` is `service_role` (and `anon`
for the public key) and pass them to the script as process environment
variables for that single run:

```powershell
$env:SUPABASE_URL = "https://<ref>.supabase.co"
$env:SUPABASE_ANON_KEY = $anon.api_key
$env:SUPABASE_SERVICE_ROLE_KEY = $serviceRole.api_key
uv --directory backend run python -m scripts.repair_sample_templates --organization-id <uuid> --dry-run
```

Environment variables take precedence over `backend/.env`, so the local file
does not have to be modified or restored. The keys must never be printed,
logged, written to disk or committed.

Rules for handling them:

- Vercel never delivers the `service_role` key; do not try to extract it from
  the platform.
- Never commit a `.env` that points at the cloud, and never leave cloud values
  in `backend/.env` after the operation (section 9).
- Never write a credential into a scratch file. `.scratch/` is ignored by Git
  and must stay untracked; it may hold working copies and local backups, never
  keys.
- If a credential is missing, stop and report it. Do not substitute the local
  `service_role`, the access token, or a guessed value.

---

## 6. Phase 3: backup gate (destructive requests only)

This gate mirrors `docs/DEMO-DEPLOYMENT-PLAN.md` section 3 and is mandatory
before any deletion.

- [ ] Check the Supabase Dashboard for available database backups and how to
      restore them.
- [ ] Confirm that the plan allows restoring the backup. If no recoverable copy
      exists, stop and decide how to export and safeguard the data first.
- [ ] Inventory Auth users and Storage objects that must be kept or deleted.
- [ ] Record the production domain used for Auth, CORS, and testing.

As of 2026-12-03 this gate is **not satisfied**: the first two boxes are
unchecked, and no recoverable copy has been verified. A reset cannot proceed
until they are.

`supabase db dump` alone is not a complete backup; check which schemas and
objects it covers, and remember that the `documents` and `responses` buckets
hold files that live outside the schema.

---

## 7. Phase 4: destructive reset

Only after sections 3, 4, and 6, and only with explicit acceptance of the data
loss. If section 4.1 shows rows in `documents`, `document_analyses`, `risks` or
`profiles`, prefer the repair path (section 8) and report the cost of a reset
before asking for confirmation:

```powershell
supabase db reset --remote
```

The CLI prints the remote project and asks for confirmation. **Read the target
and the summary before confirming. Do not use `--yes`.** The reset deletes the
schemas created by the project and reapplies the migrations and
`supabase/seed.sql`.

What a reset does not cover, and what must be reviewed separately afterwards:

- Auth accounts (they are not part of the project schemas).
- Stored objects in the `documents` and `responses` buckets. Keep the buckets
  private and keep their policies; delete only the objects that should not
  remain.
- Anything the operator created outside the migration history.

Known constraints that make "just delete the rows" an invalid shortcut:

- `document_analyses.template_id` and `analysis_history.template_id` reference
  `extraction_templates` without `on delete` (NO ACTION), so template rows with
  history cannot be deleted.
- `extraction_templates` uses `deleted_at` (logical delete), and the system
  generic template lives in the same table with `organization_id is null`.
- A repair therefore creates a **new active version** and never mutates or
  deletes an existing row.

After the reset, review schema and security:

```powershell
supabase migration list --remote
supabase db advisors --remote --type all --level warn
```

Compare each WARN with the intentional warnings documented in
`docs/STARTUP.md` section 7.6. Do not ignore a new warning without analyzing
it.

---

## 8. Phase 5: rebuild, seed, repair

Order matters: schema, then administrator, then templates.

```powershell
# from backend/, with cloud credentials temporarily in backend/.env
uv run python -m scripts.bootstrap_admin --email <administrator-email> --organization "<team-name>"
```

Store the printed password in a password manager and change it on first sign-in.
Do not put it in Git or in chat.

Templates:

```powershell
# optional sample templates; review which version becomes active before --activate
uv run python -m scripts.seed_sample_templates --organization-id <organization-uuid> --activate

# repair rows created by the defective seeder; always preview first
uv run python -m scripts.repair_sample_templates --organization-id <organization-uuid> --dry-run
uv run python -m scripts.repair_sample_templates --organization-id <organization-uuid>
```

Behavior to rely on:

- `supabase/seed.sql` installs the generic template.
- The seeder skips rows that already exist and warns when no active version
  remains.
- The repair script creates a new active version, never modifies or deletes an
  existing row, skips and reports any row that no longer matches the defective
  output, and supports `--dry-run`.
- **Never run** `backend/scripts/seed_synthetic_portfolio.py` against the
  cloud, and never change a seeder to write with `service_role` beyond its
  documented scope.
- To create a remote demo analysis, upload
  `docs/synthetic/Synthetic_Vulnerability_Assessment.pdf` through the
  authenticated interface and run the normal flow with the DeepSeek notice and
  consent (ADR-66).

---

## 9. Phase 6: verify and clean up

Verification, in this order:

1. `supabase migration list --remote` matches the repository history.
2. The intended rows exist and the unintended rows do not, verified with a
   credentialed read (never assumed from a script exit code).
3. The production alias still answers: `/` returns `200` and
   `/api/v1/templates` returns `401` without a session.

Cleanup, always:

- Restore `backend/.env` to the local configuration.
- Delete any temporary file created during the operation. On Windows, run the
  recoverable delete as its own command:
  `rm -- "<absolute path>"`.
- Confirm `git status` shows no unexpected change, and that `.scratch/` remains
  untracked.
- Leave the local containers running in their normal state.

---

## 10. Phase 7: report

The report states, in this order:

1. What was executed, with the exact commands.
2. What was verified, and with what evidence (not "it should work").
3. What was not executed, and why.
4. What remains pending, including any gate that stayed open.

Never report a cloud change as done when only the code or the deployment
changed.

---

## 11. Known state as of 2026-12-03

- Remote migrations are synchronized through `047`; there is no migration
  `028`. Verified on 2026-12-08 with `supabase migration list --remote`.
- Migrations `044`, `045`, `046` and `047` were applied to the cloud on
  2026-12-08 with `supabase db push --remote`, after the target was verified
  in the same session. They add the deletion policy of the `responses` bucket
  and the three-parameter `public.delete_document`, the `dashboard_layouts`
  table with its policies, and the `public.risk_metrics` and
  `public.risk_metric_rows` functions (ADR-90, ADR-93). The push was additive:
  no row was deleted and no backup was taken. The table statistics of section
  4.1 were **not** re-inspected after the push.
- After the push, `https://risk-app-beta.vercel.app/` returned `200` and
  `/api/v1/templates` returned `401` without a session. The report board with
  a signed-in session was not verified from the agent side.
- The cloud is **not** empty. `supabase inspect db table-stats --remote` on
  2026-12-03 reported estimated row counts of `organizations` 1, `profiles` 6,
  `organization_members` 6, `documents` 3, `document_analyses` 1, `risks` 4,
  `chunks` 1, `jobs` 1, `audit_log` 15 and `extraction_templates` 6 (the five
  sample templates plus the system generic one). A reset would delete all of
  it; Auth accounts and Storage objects would survive as orphans.
- **The five defective sample templates were repaired on 2026-12-03.** The
  organization is `Initial team` (`81c68998-a7a9-44f7-b991-a7ed8fbf56fa`). Each
  template now has a version 2 that is active and free of reserved field names,
  its version 1 stays in the table as inactive history, and the system template
  `Generic v1` is untouched. `extraction_templates` holds 11 rows. No reset was
  needed or performed, and `documents`, `document_analyses`, `risks`, `chunks`,
  `jobs`, `audit_log`, `profiles` and `organizations` kept their counts.
- A local backup of the cloud database was taken before the write, in
  `.scratch/backup-2026-12-03/` (`data.sql` and `schema.sql`). It covers the
  database only: Auth accounts and Storage objects are not included.
- The backup gate in section 6 is still not satisfied for a future reset.
- Email delivery in production is pending (`EMAIL_FROM` and SMTP).

---

## 12. Command reference

```powershell
# target and history (read-only)
supabase --version
supabase projects list
supabase migration list --remote

# row counts without the service_role key (read-only, no row contents)
supabase inspect db table-stats --remote

# local backup of the cloud database (read-only; the file holds production data)
supabase db dump --remote --data-only --file .scratch/backup-<date>/data.sql
supabase db dump --remote --file .scratch/backup-<date>/schema.sql

# project keys for the scripts: capture into a variable, never print them
supabase projects api-keys --reveal --output-format json

# apply the pending migrations to the linked project (write; the password is
# typed at the prompt and never passed with --password; without --remote the
# command targets the local stack)
supabase db push --remote

# security review after a change
supabase db advisors --remote --type all --level warn

# destructive, never with --yes, only after the backup gate
supabase db reset --remote

# Vercel context
npx vercel ls --environment production
npx vercel inspect https://risk-app-beta.vercel.app

# documentation gate after editing any .md
$env:PYTHONIOENCODING = 'utf-8'
python (Join-Path $env:TEMP 'verificar_docs.py') 'C:\Users\Johan\Documents\Proyectos\Risk-app'
```

Environment notes for Windows PowerShell 5.1:

- `&&` and `||` are not available; use separate statements and check
  `$LASTEXITCODE`.
- Use forward slashes in paths; backslashes break in some commands.
- `rm -- "<path>"` must be the only command in its invocation.
- `Select-Object -First` shows the most recent Vercel deployments;
  `-Last` hides them.
- Do not use `uv run --env-file backend/.env pytest`: it breaks unit tests.
- Do not use `uv run python -c "<code>"`: quoting is lost; write a file.
