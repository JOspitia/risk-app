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

### S4 — Verification

1. `backend/`: `uv run pytest`, `uv run ruff check .`, `uv run mypy app`, `uv run lint-imports`.
2. `frontend/`: `npm run typecheck`, `npm run build`, `npm run test`, `npm run lint`.
3. Manual: the History block of a vulnerability shows the timeline and the actor display name, not a UUID.

## Tasks

- T1 | S1 | inline | in progress; save the uncommitted translation in granular per-layer commits on `feat/sync-origin-main-english`.
- T2 | S1 | inline | pending; rebase onto `origin/main` and resolve conflicts keeping the English identifiers.
- T3 | S2 | inline | pending; port the upstream History timeline and the actor display name into the English components, DTO, schema and API types.
- T4 | S3 | inline | pending; port migrations 039-041 to the English schema and apply them locally with `supabase db push --local`.
- T5 | S4 | inline | pending; backend and frontend verification, then the manual History check.

## Log

- L1 (2026-12-03) User request: "puedes validar en alguna rama si se realizo un cambio en este apartado de historias de vulnerabildiades History" — with the observation that the History block in `http://127.0.0.1:5173/risks?document_id=c56cacf2-247f-4aa4-861e-4f4425aca957&risk_id=e28387f3-bf1b-4012-abc7-81c085030e79` renders "Decision · Ex / User: 17984a4e-29d9-4ebb-a7d5-ad1bbdcb20dc", and that the frontend design change should be in the branch deployed to Vercel.
- L2 (2026-12-03) Validation result: the redesign exists in `origin/feat/historial-actor`, `origin/feat/historial-riesgo-timeline` and `origin/feat/seguimientos-timeline`; all three are ancestors of `origin/main` (`c270dcf`), and the Vercel production deployment was built from `main` on 2026-11-30 12:33:40, three seconds after `c270dcf` (12:33:37). The local environment runs a working tree based on `ea5f8c1`, which is 22 commits behind `origin/main` and predates the redesign.
- L3 (2026-12-03) Decision recorded: the local History block is a plain list showing `event.user_id` because the English working tree was built on the older base and lost the upstream timeline, and because the actor-name column only exists in upstream migration 041, which targets the Spanish schema.
- L4 (2026-12-03) User decision on reconciliation: "hacerlo ya que muchos de los cambios que estan es vercel no estan en dev necesito traerlos para trabajar con los cambios más actualizados, pero no quiero perder todos lo que hecho que sería traducir de epsañol a ingles por lo que diría que primero guardar todo con commits granulares actualizar con la rama de vercel resolver conflictos pero pasarlos a ingles sería lo mejor que se podría hacer".
- L5 (2026-12-03) User decision on migrations: "apicarlas si estan en ingles si estan en español no". Evidence gathered: upstream 039 and 040 are written in Spanish and target Spanish identifiers; upstream 041 has English comments but also targets Spanish identifiers. The local schema is entirely English (`risk_history`, `job_activities`, `role_permissions`, `permissions`, `roles`). The three migrations are therefore ported to the English schema and then applied; none is applied in Spanish.
