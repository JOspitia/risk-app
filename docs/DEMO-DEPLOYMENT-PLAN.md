# Step-by-Step Demo Deployment Plan

This plan resumes deployment from `main`. The `docs/despliegue-nube` branch was already merged through PR #49; PR #50 has also been merged. **Do not merge those branches again.**

The plan prepares Vercel first, leaves Supabase cleanup until the end, and deploys the code only after the remote schema is ready. The local Docker reset comes last.

> **Security note:** Resetting remote Supabase deletes data. Do not run step 5 until a recoverable backup has been verified and the target is confirmed as `risk-app` (`tygzjraxknlwyllkabid`). Do not pass secrets as arguments or paste them into chat.

## Status When Resuming

- [x] `main` contains the PR #49 deployment checklist and the PR #50 demo preparation.
- [x] The root checkout is clean and up to date.
- [x] Local backend and frontend validations passed before integrating PR #50.
- [x] Supabase CLI 3.4.0 recognizes the linked `risk-app` project.
- [x] Supabase and Vercel sessions were started.
- [x] Remote Supabase verified on 2026-12-03: the remote history matches the local one through `041` (40 migrations; there is no `028`).
- [x] Vercel project `risk-app/risk-app` created, linked to `JOspitia/risk-app`, with Production branch `main`.
- [x] Vercel configured with root `backend`, external files included, and frontend build output directed to `backend/dist`.
- [x] Five Supabase variables added to Production without printing their values.
- [x] `CORS_ORIGINS` and `VITE_API_BASE_URL` are set to the production origin `https://risk-app-beta.vercel.app`; `risk-app.vercel.app` belongs to a different project and must not be used.
- [ ] Complete `EMAIL_FROM` and the SMTP variables once an approved sender and a provider are known.
- [ ] Verify a recoverable backup before cleaning up Supabase.
- [x] The remote history contains `038`, and the remote schema matches the local one through `041`.

The remote query performed on 2026-12-03 confirmed that the remote history matches the local one through `041` (40 migrations; there is no migration `028`). Check the history again immediately before changing the cloud environment.

## 0. Complete Local Validation of the New Migration

The unit, contract, and frontend tests passed before PR #50, but the integration test for the pentest PDF attachment still needs to run against local Supabase. Before changing the remote project, validate the same schema and migration `038` locally. This reset deletes local development data; first preserve any fixtures that are needed.

From the repository root:

```powershell
supabase start
supabase db reset
```

With `backend/.env` pointing to local Supabase, run this from `backend/`:

```powershell
uv run pytest tests/integration/test_risks.py -k respuestas_pdf_privadas_se_asocian_a_vulnerabilidad_y_pentest
```

The result must be PASS, and migration `038` must be applied locally. If it fails, fix the issue and validate again before continuing to remote Supabase.

## 1. Prepare Vercel Without Deploying Yet

From the repository root, the session is already signed in and the `risk-app` project has been created in the `risk-app` team. The project is connected to GitHub (`JOspitia/risk-app`), with `main` as the production branch. The local link is stored in `.vercel/`, which Git ignores.

```powershell
npx vercel project inspect risk-app --scope risk-app
npx vercel env ls --environment production --scope risk-app --project risk-app
```

The Vercel root is `backend`: it contains `api/index.py` and `pyproject.toml`, which the Python runtime requires. `backend/vercel.json` installs frontend dependencies from `../frontend`, runs its build, copies `frontend/dist` to `backend/dist`, and rewrites API routes. This root was chosen because a Vercel build confirmed that it does not recognize a Python function in `backend/api` when the project root is the monorepo root.

Local verification confirmed that `npm --prefix ../frontend ci --legacy-peer-deps`, the Vite build, and copying to `backend/dist` work. `npx vercel build --prod` could not finish on Windows because the CLI cache could not create symlinks (`EPERM`); validate the remote build when the project is ready. The five Supabase variables are already in Production; `CORS_ORIGINS` and `VITE_API_BASE_URL` are set to the production origin, and only `EMAIL_FROM` and the SMTP variables are still pending:

| Status | Scope | Variable | Expected value |
|---|---|---|---|
| Configured | Frontend | `VITE_SUPABASE_URL` | HTTPS URL for `risk-app` |
| Configured | Frontend | `VITE_SUPABASE_PUBLISHABLE_KEY` | Publishable key; never the secret/service key |
| Configured | Frontend | `VITE_API_BASE_URL` | `https://risk-app-beta.vercel.app` |
| Configured | Backend | `SUPABASE_URL` | HTTPS URL for `risk-app` |
| Configured | Backend | `SUPABASE_ANON_KEY` | Publishable key used by the backend SDK |
| Configured as a secret | Backend | `SUPABASE_SERVICE_ROLE_KEY` | Supabase secret key |
| Configured | Backend | `CORS_ORIGINS` | `https://risk-app-beta.vercel.app`; never `*` |
| Pending | Backend | `EMAIL_FROM` | Real sender approved for the demo |

If real email delivery will be tested, also configure `EMAIL_SMTP_HOST`, `EMAIL_SMTP_PORT`, and, if required by the provider, `EMAIL_SMTP_USERNAME`, `EMAIL_SMTP_PASSWORD`, and `EMAIL_SMTP_TLS`. Without a real provider and SMTP credentials, leave the email-delivery test pending; `EMAIL_FROM` alone does not enable sending.

Do not automatically reuse Production secrets in Preview or Development. `DEEPSEEK_API_KEY` may exist only in Production under the narrowly scoped ADR-66 exception; it does not authorize analyzing real or confidential documents.

## 2. Check the Target and Current Supabase State

The Supabase session is already signed in. The query run from the root checkout confirmed that the linked target is `risk-app` (`tygzjraxknlwyllkabid`) and showed `001`–`011` applied, with later migrations through `038` pending (no `028`). Repeat the query immediately before a remote operation:

```powershell
supabase migration list --remote
```

Verify that the output identifies `risk-app` and ref `tygzjraxknlwyllkabid`. Compare the remote history with local migrations through `038`. Do not continue if the target or history differs from what is expected.

The Postgres password is different from the application keys and the Supabase access token. Enter it only when the CLI prompts for it; do not include it in shell history.

## 3. Verify a Recoverable Backup Before Cloud Cleanup

Before deleting anything:

- [ ] Check the Supabase Dashboard for available database backups and how to restore them.
- [ ] Confirm that the plan allows restoring the backup; if no recoverable copy exists, stop and decide how to export and safeguard the data before proceeding.
- [ ] Inventory Auth users and Storage objects that must be kept or deleted.
- [ ] Record the Vercel domain to use for Auth, CORS, and testing.

Do not treat `supabase db dump` alone as a complete backup without checking which schemas and objects it covers. The database and Storage files need a backup strategy that supports restoring them.

## 4. Complete Supabase Project Configuration

After confirming the backup:

- [ ] Check Auth → URL Configuration: set the demo domain as `Site URL` and add the required redirect URLs.
- [ ] Confirm that private variables used for bootstrap belong to `risk-app`, not local Supabase.
- [ ] Keep the `documents` and `responses` buckets private; the deployment must apply their policies through migrations, not make them public.

## 5. Clean and Rebuild the Remote Schema

The previous request authorized cleaning demo data, but this operation is still destructive. Do it only after step 3 and check the target printed by the CLI:

```powershell
supabase db reset --remote
```

The CLI must show the remote project and ask for confirmation before deleting anything. **Read the target and summary before confirming; do not use `--yes` to bypass this review.** The remote reset deletes the schemas created by the project and reapplies migrations and `supabase/seed.sql`.

Do not treat the reset as a cleanup of all Supabase resources: separately review Auth accounts and stored objects afterward. Delete test users and old objects that should not remain in the demo; preserve the buckets and their policies. Perform this inventory through the Supabase Dashboard/API and verify the result before seeding new data.

Then review the schema and security:

```powershell
supabase migration list --remote
supabase db advisors --remote --type all --level warn
```

Confirm that migrations through `038` are applied. Compare each WARN with the six intentional warnings documented in `docs/STARTUP.md` §7.6; do not ignore new warnings without analyzing them.

## 6. Create the Administrator and Demo Data

Temporarily point `backend/.env` to the `risk-app` credentials and run the demo's real administrator bootstrap from `backend/`:

```powershell
uv run python -m scripts.bootstrap_admin --email <administrator-email> --organization "<team-name>"
```

Store the temporary password printed by the script in a secure password manager and change it on first sign-in. Do not put it in Git or chat.

Optional test data, only if additional accounts are needed to explore roles:

```powershell
uv run python -m scripts.seed_users
```

This script creates synthetic test users in Auth; do not run it if the demo should contain only the administrator.

`supabase/seed.sql` installs the generic template. `backend/scripts/seed_sample_templates.py` is optional and requires an existing organization; review which template will be activated before using `--activate`. Templates created by an earlier version of that script can be repaired with `backend/scripts/repair_sample_templates.py`: it creates a new active version and never modifies an existing row, and it skips and reports any row that does not match the defective output. Run it with `--dry-run` first to see what would change, and run it against the cloud only with explicit authorization.

**Do not run** `backend/scripts/seed_synthetic_portfolio.py` against the cloud: it explicitly protects local Supabase. Do not bypass that protection. To create a remote demo analysis, upload `docs/synthetic/Synthetic_Vulnerability_Assessment.pdf` through the authenticated interface and run the normal flow with the DeepSeek notice and consent. The submitted text must come exclusively from that approved synthetic PDF, per ADR-66; do not use other documents or change the seeder to write with `service_role`.

After running the scripts, remove cloud credentials from the local `.env` and restore the local configuration before starting Docker again.

## 7. Deploy to Production

Only after verifying migrations, buckets, users/seeders, and variables:

```powershell
npx vercel --prod
```

The deployment is built from source; Vercel does not run `docker-compose.yml` or the backend Dockerfile. The project is connected to GitHub with `main` as its production branch, so merging into `main` also triggers a production deployment on `https://risk-app-beta.vercel.app`.

## 8. Verify the Published Demo

Replace `<demo-domain>` with the Production domain:

```powershell
curl.exe -i https://<demo-domain>/health
curl.exe -i https://<demo-domain>/api/v1/auth/me
```

Expected results without a session: `/api/v1/auth/me` returns `401`, and a preflight from the app origin returns `Access-Control-Allow-Origin` with that origin. In production `backend/vercel.json` rewrites `/health` to `index.html`, so it answers `200` with the application shell, not with the API health payload. Then sign in and verify:

- [ ] The administrator can sign in, see their organization, and has the expected permissions.
- [ ] The interface loads and calls the API without CORS errors.
- [ ] An approved synthetic PDF uploads to private Storage and is analyzed in the browser.
- [ ] Results appear in the list and risk management; search, details, and export work.
- [ ] Response attachments remain private and are accessible only with a session and permission.
- [ ] Test email delivery only if the SMTP provider is configured; otherwise record it as pending.
- [ ] Review Vercel logs for errors without logging document text or secrets.

## 9. Reset the Local Docker Environment at the End

This step deletes local Supabase data, including the local database, test users, email messages, and Storage files. It does not affect the cloud if the CLI is still operating in local mode. **First verify that `backend/.env`, `.env`, and `frontend/.env` point to `127.0.0.1`/`localhost`, and that no remote secret key is in use.**

From the repository root:

```powershell
docker compose down
supabase stop --no-backup
supabase start
supabase db reset
docker compose up -d
```

`supabase stop --no-backup` deletes the data volumes for the current local stack; `supabase start` and `supabase db reset` start the stack again, apply migrations, and run the local seed. Do not use `supabase stop --all` or `docker system prune`; they are not needed to clean up this project.

Finally, verify that the local API responds at `http://localhost:8000/health`, the local frontend opens at `http://localhost:5173`, and Mailpit is empty. If local keys change when running `supabase start`, update the local `.env` files using the CLI output before testing.

## Repository References

- `docs/STARTUP.md` §7: Supabase access, variables, deployment, and previously verified status.
- `docs/STARTUP.md` §4–6: local Supabase and Docker, bootstrap, and test users.
- `supabase/config.toml`: local stack ports.
- `backend/vercel.json`: Python API root, frontend build, and Vercel rewrites.
- `backend/scripts/copy_frontend_dist.mjs`: copies the Vite bundle to Vercel's output directory.
- `supabase/migrations/`: versioned schema; local migrations through `038`.
