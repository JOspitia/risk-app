Feature: Sync the local English translation with the deployed `origin/main`, keeping every upstream change.
Implementation branch: `feat/sync-origin-main-english` | Base: `ea5f8c1` (`fix/vercel-monorepo-config`) | Upstream: `origin/main` = `c270dcf` | Runner: `backend/` uv + pytest, `frontend/` npm.

## Specs

### S1 — Save the uncommitted English translation, then sync with the Vercel branch

User request (verbatim):

> "puedes validar en alguna rama si se realizo un cambio en este apartado de historias de vulnerabildiades History"

> "hacerlo ya que muchos de los cambios que estan es vercel no estan en dev necesito traerlos para trabajar con los cambios más actualizados, pero no quiero perder todos lo que hecho que sería traducir de epsañol a ingles por lo que diría que primero guardar todo con commits granulares actualizar con la rama de vercel resolver conflictos pero pasarlos a ingles sería lo mejor que se podría hacer"

Requirements:

1. The uncommitted Spanish-to-English translation in the working tree is **not lost**. It is saved first, in granular commits.
2. The local branch is then updated with the branch deployed to Vercel (`origin/main`), and the conflicts are resolved.
3. The resolved result keeps the **English** identifiers, filenames, comments and UI text. Upstream features are ported into the English files, not the other way around.
4. Granular means one objective per commit, grouped by layer, each with a Conventional Commit message.

### S2 — Recover the vulnerability History redesign

User request (verbatim):

> "Decision · Ex\n\nUser: 17984a4e-29d9-4ebb-a7d5-ad1bbdcb20dc\n\n12/3/2026, 9:51:56 AM"

The deployed branch carries a redesigned History block that the local environment does not show. Verified upstream commits, all merged into `origin/main`:

| Commit | Message |
|---|---|
| `4b9bd0e` | `feat(riesgos): conserva el nombre visible del actor` |
| `1d031a4` | `feat(riesgos): presenta el historial como linea de tiempo` |
| `4850059` | `feat(seguimientos): presenta el historial en una linea de tiempo` |

Requirements:

1. The History block renders as the upstream timeline: entries grouped by event, a dot marker per group, a filter control by event type, and the exact timestamp.
2. The actor is displayed as a **display name**, never as a raw UUID. The API exposes the actor name alongside the actor id.
3. The local schema keeps the English naming (`risk_history.user_id`, `profiles.display_name`).

### S3 — Apply the upstream migrations only in English

User request (verbatim):

> "apicarlas si estan en ingles si estan en español no"

Upstream adds three migrations that target the **Spanish** schema and cannot run against the local English schema:

| Upstream migration | Upstream target | Local English schema |
|---|---|---|
| `039_visibilidad_organizacional_analista.sql` | `rol_permisos`, `analista`, `analisis.ver_todos` | `role_permissions`, `analyst`, `analyses.view_all` |
| `040_texto_actividad_analisis_ingles.sql` | `trabajo_actividades` | `job_activities` |
| `041_nombre_actor_historial_riesgo.sql` | `riesgo_historial`, `perfiles.nombres` | `risk_history`, `profiles.display_name` |

Requirements:

1. Each migration is ported to the English schema before it is applied. Nothing is applied in Spanish.
2. The ported migration keeps the upstream behavior exactly: the analyst read grant, the English activity text, and the immutable actor display name.
3. The applied migrations are recorded in `supabase/migrations/` with English filenames.

### S5 — English-only content, no Spanish compatibility aliases

> "All project-maintained content must be written in English: source code, identifiers, comments, documentation, commit messages, UI text, API contracts, machine-readable error codes, and user-facing responses."
> "Do not add Spanish prose, UI text, comments, examples, filenames, identifiers, or compatibility aliases. When Spanish legacy content is found, translate or migrate it to English instead of adding a second Spanish/English representation."

The ported upstream deltas must not introduce Spanish, and the Spanish compatibility alias layer that the translation left in the frontend (`nombre_archivo`, `creado_en`, `ruta_archivo` over the canonical `file_name`, `created_at`, `file_path`) must be removed: the alias layer makes the components read fields the English API never emits, so the acceptance-file names and dates render empty.

### S6 — Half-translated contract defects

The document registration request schema declared `assessment_name` while the frontend, the database column (`documents.evaluation_name`) and the alias map all use `evaluation_name`; the API answered `422` to every document upload. The risk code was read from `data["codigo"]` while the English risk data carries `data["code"]`, so the pentest response exposed the raw risk key instead of the finding code. Both are fixed by the canonical English name.

### S4 — Verification

1. `backend/`: `uv run pytest`, `uv run ruff check .`, `uv run mypy app`, `uv run lint-imports`.
2. `frontend/`: `npm run typecheck`, `npm run build`, `npm run test`, `npm run lint`.
3. Manual: the History block of a vulnerability shows the timeline and the actor display name, not a UUID.

## Tasks

- T1 | S1 | inline | done; the uncommitted translation is saved in 10 granular per-layer commits on `feat/sync-origin-main-english` (`6abb250` schema and seed, `bca0271` domain, `55e5ef7` application, `1ff2594` adapters, `775df1a` backend tests, `98e74d5` backend tooling, `f0793b7` frontend source, `716a1ff` frontend tests, `372a517` frontend tooling, `c7e65cd` documentation).
- T2 | S1 | inline | done; rebased onto `origin/main` (`c270dcf`). Rename detection matched the Spanish-to-English renames; the modify/delete conflicts were resolved by keeping the English files, and the two `add/add` conflicts were resolved explicitly: `backend/vercel.json` takes the upstream version (commit `55b59cb`, ADR-73, which removed the build commands and routes `/api/v1/(.*)` to `/api`), and `backend/scripts/copy_frontend_dist.mjs` takes the English version with the same behavior plus a clear error when the frontend build is missing.
- T3 | S2 | delegated | in progress; four writers port the upstream deltas into the English files over disjoint surfaces.
- T4 | S3 | delegated | pending; port migrations 039-041 to the English schema and apply them locally with `supabase db push --local`.
- T5 | S4 | inline | pending; backend and frontend verification, then the manual History check.
- T6 | S1 | delegated | done; ADR-67 to ADR-73 are recorded in English in `docs/ARCHITECTURE.md`, `docs/PENDING-DECISIONS.md` and the user stories were updated with the new analyst default.
- T7 | S5 | delegated | done; the frontend compatibility alias layer is removed: `riskResponses.ts` returns the API payload unchanged, `templates.ts` reads `created_at`, `organization_id`, `analyses` and `versions`, and `RiskPortfolioList`, `FollowUpsView`, `DocumentAnalysisView` and `DocumentDetailsView` read the canonical names.
- T8 | S5 | delegated | done; the Spanish identifiers and comments this work touched are English in `use_cases/documents.py`, the three test files, migration 003 and the implementation plan.
- T9 | S6 | inline | done; `assessment_name` renamed to `evaluation_name` across the domain entity, the use case, the HTTP schemas, the Supabase adapter and the unit test; the risk code now reads `data["code"]` in the router and in the use case; `expiration_date` returned to `due_date`.
- T10 | S4 | inline | done; the snapshot was regenerated from the application (`UPDATE_OPENAPI_SNAPSHOT=1 pytest tests/contract`) and the frontend types with `npm run api:types`. The regeneration changed no route: the risk schemas moved from Spanish to English and the document contract carries `due_date`, `status` and `job`.
- T11 | S5 | delegated | done; the frontend is aligned with the regenerated contract: the English schema names, the `status` and `job` document fields, the `detail` error field, the English `variant` prop of `Button`, and the `exactOptionalPropertyTypes` and `never` diagnostics are gone. `npm run typecheck` exits 0 and the suite passes 64 files / 375 tests.
- T12 | S4 | inline | pending; the manual History check against the rebuilt stack.

### Upstream deltas that must be ported into the English files

Source of truth for every item: `git show origin/main:<spanish path>`. The Spanish path is listed because upstream kept the Spanish filenames.

| Upstream path | English counterpart | Upstream change |
|---|---|---|
| `backend/app/application/dto/riesgos.py` | `backend/app/application/dto/risks.py` | add the actor display name to the history DTO |
| `backend/app/application/use_cases/riesgos.py` | `backend/app/application/use_cases/risks.py` | pass the actor display name when mapping a history row |
| `backend/app/adapters/http/schemas/riesgos.py` | `backend/app/adapters/http/schemas/risks.py` | expose the actor display name in the response schema |
| `backend/app/adapters/supabase/riesgos.py` | `backend/app/adapters/supabase/risks.py` | select the actor display name column with the history rows |
| `backend/app/application/use_cases/documentos.py` | `backend/app/application/use_cases/documents.py` | `obtener_visible(document_id)` for the download, and the organization scope as the default filter |
| `backend/app/adapters/http/routers/documentos.py` | `backend/app/adapters/http/routers/documents.py` | the organization scope as the default filter |
| `frontend/src/components/RiesgoDetalleDialogo.vue` | `frontend/src/components/RiskDetailsDialog.vue` | the History timeline: grouping, filter control, dot marker, exact timestamp, actor display name |
| `frontend/src/components/EnlaceBoton.vue` | `frontend/src/components/LinkButton.vue` | new component |
| `frontend/src/views/ReportesView.vue` | `frontend/src/views/ReportsView.vue` | new view, merged with the English file that already exists |
| `frontend/src/views/ResumenRiesgosPortafolioView.vue` | `frontend/src/views/RiskPortfolioSummaryView.vue` | new view |
| `frontend/src/views/SeguimientosView.vue` | `frontend/src/views/FollowUpsView.vue` | the follow-up history as a timeline |
| `frontend/src/views/RiesgosView.vue` | `frontend/src/views/RisksView.vue` | upstream behavior changes |
| `frontend/src/views/DocumentosView.vue` | `frontend/src/views/DocumentsView.vue` | the organization scope as the default filter, document preview |
| `frontend/src/views/AceptacionesView.vue` | `frontend/src/views/AcceptancesView.vue` | upstream behavior changes |
| `frontend/src/views/DocumentoAnalisisView.vue` | `frontend/src/views/DocumentAnalysisView.vue` | upstream behavior changes |
| `frontend/src/views/ResumenRiesgosView.vue` | `frontend/src/views/RiskSummaryView.vue` | upstream behavior changes |
| `frontend/src/views/TrabajosView.vue` | `frontend/src/views/JobsView.vue` | upstream behavior changes |
| `frontend/src/components/PortafolioListaRiesgos.vue` | `frontend/src/components/RiskPortfolioList.vue` | upstream behavior changes |
| `frontend/src/components/AppShell.vue` | `frontend/src/components/AppShell.vue` | contain the scroll and the dialog in the viewport |
| `frontend/src/components/Dialogo.vue` | `frontend/src/components/Dialog.vue` | contain the dialog in the viewport |
| `frontend/src/router/index.ts` | `frontend/src/router/index.ts` | the new report and portfolio summary routes |
| `frontend/src/api/types.ts` | generated | regenerate from the OpenAPI snapshot, never hand-edit |
| `backend/tests/contract/openapi.json` | generated | regenerate from the application |

The English contract for the actor display name: the history event exposes `user_name` (`string | null`) beside `user_id`, matching the English schema column `risk_history.user_name`.

## Log

- L1 (2026-12-03) User request: "puedes validar en alguna rama si se realizo un cambio en este apartado de historias de vulnerabildiades History" — with the observation that the History block in `http://127.0.0.1:5173/risks?document_id=c56cacf2-247f-4aa4-861e-4f4425aca957&risk_id=e28387f3-bf1b-4012-abc7-81c085030e79` renders "Decision · Ex / User: 17984a4e-29d9-4ebb-a7d5-ad1bbdcb20dc", and that the frontend design change should be in the branch deployed to Vercel.
- L2 (2026-12-03) Validation result: the redesign exists in `origin/feat/historial-actor`, `origin/feat/historial-riesgo-timeline` and `origin/feat/seguimientos-timeline`; all three are ancestors of `origin/main` (`c270dcf`), and the Vercel production deployment was built from `main` on 2026-11-30 12:33:40, three seconds after `c270dcf` (12:33:37). The local environment runs a working tree based on `ea5f8c1`, which is 22 commits behind `origin/main` and predates the redesign.
- L3 (2026-12-03) Decision recorded: the local History block is a plain list showing `event.user_id` because the English working tree was built on the older base and lost the upstream timeline, and because the actor-name column only exists in upstream migration 041, which targets the Spanish schema.
- L4 (2026-12-03) User decision on reconciliation: "hacerlo ya que muchos de los cambios que estan es vercel no estan en dev necesito traerlos para trabajar con los cambios más actualizados, pero no quiero perder todos lo que hecho que sería traducir de epsañol a ingles por lo que diría que primero guardar todo con commits granulares actualizar con la rama de vercel resolver conflictos pero pasarlos a ingles sería lo mejor que se podría hacer".
- L6 (2026-12-03) Commit slice boundary: the translation snapshot is 41909 authored changed lines across 10 commits, far beyond the ~400-line reviewable slice. The commits are a safety net to keep the work recoverable, not a reviewable delivery. The delivery shape is a user decision at publication time.
- L7 (2026-12-03) Rebase completed on `feat/sync-origin-main-english`. The rebase re-applied the 10 translation commits over `origin/main`. Resolution rules applied: keep the English file and drop the Spanish one when upstream modified the Spanish path; take the English file as the base when both sides modified it, and port the upstream delta afterwards; take the upstream file for `backend/vercel.json`, because commit `55b59cb` (ADR-73) is the deployed configuration.
- L8 (2026-12-03) Remaining upstream content that the rebase left out of the English tree is listed in the task table above. Nine Spanish-named files survive in the tree because upstream added them after the translation base: `frontend/src/components/EnlaceBoton.vue`, `frontend/src/components/RiesgoDetalleDialogo.spec.ts`, `frontend/src/views/ReportesView.vue`, `frontend/src/views/ReportesView.spec.ts`, `frontend/src/views/ResumenRiesgosPortafolioView.spec.ts`, `frontend/src/views/ResumenRiesgosView.spec.ts`, `frontend/src/views/SeguimientosView.spec.ts`, `supabase/migrations/040_texto_actividad_analisis_ingles.sql` and `supabase/migrations/041_nombre_actor_historial_riesgo.sql`. Each one is ported to its English counterpart and the Spanish file is removed.
- L9 (2026-12-03) Commit slice boundary for the port: the port lands in 12 commits that follow the same ~400-line reviewable rule as the translation snapshot, but the frontend views alone exceed it, because the upstream port carries the behavior changes and the `variant` rename across every screen. The delivery shape (one pull request or a chain of them) is a user decision at publication time.
- L10 (2026-12-03) Half-translated contract defects found while verifying, all fixed: the registration request declared `assessment_name` while the frontend, the column `documents.evaluation_name` and the project's own alias map use `evaluation_name`, so every document upload answered 422; the risk code was read from `data["codigo"]` while the English risk data carries `data["code"]`, so the pentest response exposed the internal UUID key; the document due date had been renamed to `expiration_date`, a name no column, no alias and no upstream contract uses, while the frontend sent and read `due_date`.
- L11 (2026-12-03) The regenerated contract changes no route. It renames the risk schemas from Spanish to English (`HistorialRiesgoResource` becomes `RiskHistoryResource`) and renames three document fields (`state` becomes `status`, `trabajo` becomes `job`, `due_date` stays). The frontend is realigned to it in T11.
- L12 (2026-12-03) The backend suite reports 135 failures in 26 unit test files, unchanged by this work. Every failure is the pre-existing incomplete translation of the test layer: Spanish test doubles and fixtures against the English application (`AnalisisVigente.__init__() got an unexpected keyword argument 'documento_id'`, `'InMemoryAuditRepository' object has no attribute 'record'`, `'DataClient' object has no attribute 'select'`), plus the issuer-dependent authentication tests that need a Supabase project instead of the local stack. The application code, the contract test and the tests this work touched pass.
