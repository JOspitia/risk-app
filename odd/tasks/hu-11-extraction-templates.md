# HU-11 — Extraction Templates

Feature implementation notes for `docs/HU/HU-11-EXTRACTION-TEMPLATES.md`.
Continue from the repository-root checkout on branch `feat/hu-11-plantillas-de-extraccion`, based on
`main@f76f53b` (including HU-13). The temporary worktree is no longer the working environment.

---

## Specs

Specs quote text from `docs/HU/HU-11-EXTRACTION-TEMPLATES.md`. Each `S#` is a
work unit.

### S1 — Scope and location

User request (translated): “Okay, let’s do the same: create a new branch from main, which already has HU-09. You can also update HU-10 if you want, but I’ll be working on that and it may change later. Start working on HU-11.”

- Build HU-11 **from `main`** on its own branch.
- Do **not** reimplement anything HU-11 needs from HU-10 that is absent from `main`.

### S2 — A template is identified by (organization, name)

The version is a **column in the same table** (`plantillas_extraccion`), not a separate table. There
is no column grouping versions, so the pair **(organizacion_id, nombre)** identifies
a template.

> “**Versioning.** The version is a **column in the same table**, not a separate table: each
> edit inserts a new row with `version = version_anterior + 1`, and previous rows are
> retained with `activa = false`.”

- Editing **does not change the name**: it creates a new version with the same name. The name is not
  part of the edit contract; if the client sends it, ignore it (CE-04 says the client’s
  organization is ignored, and the name plays the same role).
- A duplicate name in the same organization returns **409** (SP-09).

### S3 — Guarantee one active version in the database

> “Given a template with multiple versions, when queried, exactly one version
> has `activa = true`.”

- Enforce this with **a partial unique index**, not only a use-case check: the database
  must prevent two active versions even if two admins edit simultaneously (SP-10).
- The index also covers system templates (`organizacion_id` is null). In PostgreSQL, these do
  NOT conflict in a regular index because `NULL != NULL`; the key uses
  `coalesce(organizacion_id, ...)`.

### S4 — Editing is atomic

> “Given a template with an active version, when it is edited and inserting the new version fails,
> the previous version remains active and no partial version is left behind.”

- Deactivating the previous version and inserting the new one is **one transaction**; in v1, this is
  a PostgreSQL RPC (`SKILL.md` 6.1: atomicity belongs in the function).
- The RPC is `security definer`, checks permission **in its body**, and has a closed ACL
  (ADR-37): `revoke` from `public` and `anon`, `grant` to `authenticated`.

### S5 — Activation and deactivation are also atomic

> “The administrator selects a previous version and activates it. The backend deactivates the current active version
> and activates the selected one in a transaction.”

> “The template currently in use is **deactivated** | Allowed. In-progress analyses use the version
> already in memory; new analyses fail with 422 until a version is activated | 200 / 422”

- Activation and deactivation are the same RPC with one parameter.

### S6 — Validate the schema against the engine’s supported subset

> “Given a schema containing `oneOf`, when saving is attempted, the response is 422 and names the
> unsupported construct, and no version is saved.”

> “A schema with constructs unsupported by the engine is a save-time error, not a later execution
> failure.”

- The supported subset is defined in `SKILL.md` 10.3: `type`, `properties`, `required`, `items`,
  `enum`, `additionalProperties: false`, `type: ["string","null"]`. Reject `oneOf`, `anyOf`,
  `allOf`, `not`, `patternProperties`, `dependentSchemas`, and `if/then/else`.
- **Validation is performed by the backend** (HU assumption 4): the client is not a trust
  boundary. No function currently validates the **template schema** against this subset: it must
  be implemented, and the error must **name** the prohibited construct.
- The 422 error is a domain error (`EsquemaPlantillaInvalidoError`), not ad hoc prose.

### S7 — Template limits

| Parameter | Value | Note |
|---|---|---|
| `version_inicial` | 1 | The first version of every template. Assigned by the server (CE-01) |
| `max_campos_por_plantilla` | 30 | `[PROPOSED]` in the HU. **Assumption applied**: 30, as a domain constant |
| `max_longitud_instruccion` | 4000 | `[PROPOSED]` in the HU. **Assumption applied**: 4000, as a domain constant |
| `plantilla_semilla_v1` | included | `[DECIDED]`: already seeded in `supabase/seed.sql` and migration 021 |

- The server assigns `version` and `activa`; ignore them if the client sends them (CE-01,
  CE-02).

### S8 — Permissions

> “Given a user without `plantillas.editar`, when they call `POST /api/v1/plantillas` through the API,
> the operation is denied even if the router allows it.”

- `plantillas.editar` is required to create, edit, activate, and deactivate. **Only admins** have it.
- `plantillas.ver` is required to read (list and details). All three roles have it.
- Check permission **in the use case**, before querying the row (ADR-30).

### S9 — Error paths

| Case | Behavior | Code |
|---|---|---|
| SP-01 | Missing `plantillas.editar` | 403 |
| SP-02 | The schema is not valid JSON | 422 with the parse error |
| SP-03 | The schema uses `oneOf` or another unsupported construct | 422 **names the construct** |
| SP-04 | The schema has more fields than the maximum | 422 |
| SP-05 | The instruction is too long | 422 |
| SP-06 | The template belongs to another organization | 404 |
| SP-07 | A non-admin edits a system template (`organizacion_id` is null) | 403 |
| SP-08 | The template to edit does not exist | 404 |
| SP-09 | The name already exists in the organization | 409 |
| SP-10 | Two admins edit simultaneously | 409, enforced by the active-version unique index |
| SP-11 | The template has no active version | 422 when analyzing with it |
| SP-12 | The template in use is deactivated | Allowed; new analyses fail with 422 |

### S10 — Analysis fails with an explanation when no version is active

> “Given a template with no active version, when analysis is attempted with it, the response is 422
> and says the template has no active version.”

- **Resolution decision (ADR):** the organization template **takes precedence over** the system
  template, whether active or not. If the organization has a template and none of its versions is
  active, analysis fails with **422** and does **not** silently fall back to the system template.
- If the organization has no template, use the system template; if none exists, return 404.

### S11 — Deactivation does not break analyses

> “Given a template associated with 200 analyses, when it is deactivated, all 200 analyses
> remain queryable and show their version.”

- Deactivation changes `activa`; it does not delete or modify `analisis_documentos`. There is no
  delete endpoint (CE-05): a template associated with analyses is never deleted.

### S12 — Endpoints

| Method | Path | Behavior | Permission |
|---|---|---|---|
| GET | `/api/v1/plantillas` | Lists visible templates with their version and active status | `plantillas.ver` |
| POST | `/api/v1/plantillas` | Creates a template (version 1, active) | `plantillas.editar` |
| GET | `/api/v1/plantillas/{id}` | Details: template, versions, and analysis count for each | `plantillas.ver` |
| PUT | `/api/v1/plantillas/{id}` | Edits by creating a new version | `plantillas.editar` |
| PUT | `/api/v1/plantillas/{id}/versiones/{version}/activar` | Activates that version | `plantillas.editar` |
| PUT | `/api/v1/plantillas/{id}/versiones/{version}/desactivar` | Deactivates that version | `plantillas.editar` |

- The last two routes **did not exist** in `docs/ARCHITECTURE.md`: add them to the contract
  (and record them in an ADR because they change the API contract).
- `GET /api/v1/plantillas/activa` (used by the pipeline) **keeps its name**: its internal
  semantics change according to the S10 resolution rule.
- The response envelope remains unchanged (`SKILL.md` 1.9), and resources are the security
  boundary: expose what the client needs from a template, not internal columns.

### S13 — Frontend: two screens and one missing component

- The screen map in `docs/FRONTEND-ARCHITECTURE.md` already includes both routes:
  `/plantillas` (HU-11, `plantillas.ver`) and `/plantillas/:id` (HU-11, `plantillas.editar`). Neither
  exists yet.
- The list screen shows visible templates, their organization (EC-02), and whether each is active.
- The edit screen contains name (creation only), instruction, and **JSON schema** (text), with
  field-level errors that are always visible.
- **The `CampoAreaTexto` component is missing**: the design-system inventory requires it for “a
  template schema,” but it does not exist. Create it according to system rules (label above,
  32 px field, square corners, 2 px focus ring, help text below).
- Edit the **schema** as raw JSON (out of scope 1: no visual editor).
- Applicable rules: one primary button per screen; all three required states (`Cargando`,
  `EstadoVacio`, `AvisoEnLinea`); no glassmorphism, rounded corners, or emoji.

### S14 — Comparison with the already-implemented HU

- HU-10 already reads the active template (`GET /plantillas/activa`) and compares reanalysis using
  `plantilla_version`. HU-11 **does not** reimplement this: it changes the resolution rule (S10) and
  the existing `ConsultarPlantillaActiva` use case.
- `plantillas.editar` is a **new** frontend permission: enable the edit button with
  `permisos.tiene('plantillas.editar')`.

---

## Tasks

| ID | Spec | Task | Location | Commit |
|---|---|---|---|---|
| T1 | S2, S3 | Migration `029_template_active_version.sql`: active-version unique index and both RPCs | inline (parent) | `f5e2deb` |
| T2 | S6, S7 | Domain service validating the template schema against the engine-supported subset | backend writer | `fd14940` |
| T3 | S8, S9, S10, S11 | Use cases: list, details, create, edit, activate, and deactivate | backend writer | `981feb5` |
| T4 | S4, S5 | PostgreSQL RPCs: edit (deactivate + insert) and change the active version | inline (parent) | `f5e2deb` |
| T5 | S12 | HTTP: router, schemas, and resources for the six routes | backend writer | `63ad507` |
| T6 | S1..S12 | Backend tests for acceptance criteria and error paths | root, `backend/tests/integration/test_templates.py` | completed; 10 integration tests passed on 2026-12-02 |
| T7 | S13 | Frontend: template service, `CampoAreaTexto` component, and both screens | frontend writer | `b3de88d`, `bea5800`, `eb74746` |
| T8 | S13 | Frontend tests for both screens | frontend writer | `9544444` |
| T9 | S10, S12 | Documentation: ADR-50 through ADR-53 and ADR-55, endpoint contract, and this document | inline (parent) | this commit |
| T10 | S1..S14 | Full verification: pytest, ruff, mypy, lint-imports, frontend test/typecheck/build | inline (parent) | this commit |

---

## Log

- **L1** (literal user request, translated): “Okay, let’s do the same: create a new branch from
  main, which already has HU-09. You can also update HU-10 if you want, but I’ll be working on it
  and it may change later. Start working on HU-11.”
- **L2** (location, updated 2026-11-29): root checkout `C:/Users/Johan/Documents/Proyectos/Risk-app`,
  branch `feat/hu-11-plantillas-de-extraccion`, rebased onto `main@9300753` (including HU-10).
- **L3** (evidence, code mapping): the `plantillas_extraccion` table already exists with `version` as
  a column; the unique active-version index does **not** exist; no template RPC exists; the only
  endpoint is `GET /api/v1/plantillas/activa`.
- **L4** (evidence, code mapping): `plantillas.editar` already exists in the permission matrix and
  is assigned **only to admin**; all three roles have `plantillas.ver`.
- **L5** (evidence, code mapping): there is **no** function that validates a template schema against
  the engine-supported subset. `validacion_analisis.py` validates a **value** against a schema,
  which is a different operation.
- **L6** (decision): a template is identified by (organization, name), and editing does not change
  the name. Without a column grouping versions, the name is what groups them.
- **L7** (decision): the organization template **takes precedence over** the system template,
  whether active or not. If no version is active, analysis fails with 422 instead of silently
  falling back to the system template (S10).
- **L8** (decision): activation and deactivation use one RPC with a parameter; editing uses another
  RPC that deactivates and inserts. Both are `security definer` with a closed ACL (ADR-37).
- **L9** (user-story gap): HU section 7.4 describes activating a version, but the route was missing
  from the API contract. Add `PUT /plantillas/{id}/versiones/{version}/activar` and
  `.../desactivar`, and record this as an ADR.
- **L10** (explicit assumptions): `max_campos_por_plantilla = 30` and
  `max_longitud_instruccion = 4000` are `[PROPOSED]` in the HU; apply them as domain constants and
  record them as assumptions.
- **L11** (ADR numbering, 2026-11-29): `main` ends at **ADR-47**, and the HU-10 branch adds
  **ADR-48 and ADR-49**. HU-11 starts from `main`, so using 48 and 49 would **conflict** with HU-10
  when merged. Therefore HU-11 starts at **ADR-50**: numbers 48 and 49 belong to HU-10, explicitly.
  HU-11's ADRs are ADR-50 (template identity and unique active version), ADR-51 (editing is atomic
  in one RPC), ADR-52 (the organization template takes precedence over the system template), and
  ADR-53 (schema validation occurs in the backend).
- **L12** (initial location): HU-11 was initially developed in a separate temporary worktree;
  the user later asked to continue in the root checkout. Unrelated local changes were preserved.
- **L13** (migration numbering, 2026-11-29): HU-11's migration is **029**, not 028. The HU-10
  branch (at the root) already uses 027, and the Supabase CLI tracks migrations by **numeric
  prefix**: if two migrations have the same number, the second is silently skipped and the schema
  is left incomplete. Using 029 avoids a collision. If HU-10 adds another migration, it can use
  028 without issue.
- **L14** (environment): the HU-11 worktree does **not need** the `risk-app-api` or
  `risk-app-frontend-dev` containers: those belong to the root checkout (with HU-10) and remain
  running there. It does need the shared local Supabase stack (`supabase_db_risk-app`,
  `supabase_auth_risk-app`, `supabase_rest_risk-app`, `supabase_storage_risk-app`): integration
  tests communicate with it over HTTP, and the API runs as a process, without a container.
- **L15** (migration 029, manually applied): the CLI could not apply it because the local database
  had HU-10's **027** applied, while the HU-11 worktree (branched from `main`) did not contain that
  file. The CLI reported “Remote migration versions not found in local migrations directory.” It
  was applied with `psql` to the container and manually recorded in
  `supabase_migrations.schema_migrations` (`029 | plantillas_version_activa`). Both functions and
  the index were verified in the database. **User warning:** running `supabase db reset` from the
  root reapplies only the root migrations, so migration 029 disappears from the database and must
  be applied again.
- **L16** (status when the writers were paused, 2026-11-29): the user asked to pause both writers
  and commit the work completed so far. The domain (schema validation, ports, errors), six use cases,
  adapter, six HTTP routes, migration with two RPCs and the index, complete frontend (service,
  `CampoAreaTexto`, list and editor), and frontend tests were **complete**. HU-11 backend tests (T6)
  were **pending**: the backend writer paused just before writing them, so **no HU acceptance
  criterion yet had a backend test**. The code passed `mypy`, `ruff`, and `lint-imports`, and the
  remaining 405 suite tests passed, but HU-11 behavior itself was untested. This was the first task
  on resumption.
- **L17** (verification, 2026-11-29): `pytest` -> **405 passed** (the only failure was the contract
  snapshot, which was regenerated); `ruff check` was clean (one line over 100 characters was
  corrected); `mypy` reported no issues in 115 files; all four `lint-imports` contracts remained
  intact. Frontend: `npm run test` -> **279 tests in 48 files passed**; `npm run lint` was clean;
  `npm run verificar:diseno` -> 108 files without violations. Frontend `typecheck` failed **only**
  on the new routes, already present in `frontend/src/api/types.ts` (regenerated in `a6a3d7d`):
  it was expected to pass with regenerated types, pending confirmation by a full typecheck.
- **L18** (ADR numbering): HU-11 uses **ADR-50 through ADR-53**, because `main` ends at ADR-47 and
  the HU-10 branch adds ADR-48 and ADR-49. The numbers do not collide if both branches are merged.
- **L19** (T6, 2026-11-29): integration tests were added for creation and authoritative values,
  immutable versioning, `oneOf` validation without writes, permissions, duplicate names,
  organization isolation, rejection of seed-template edits, deactivation leaving no active version,
  and seed availability. All 9 tests passed against local Supabase. The request schema had set
  `extra="forbid"`, contradicting CE-01, CE-02, and CE-04; it now ignores those fields as required
  by the HU. OpenAPI and TypeScript types were regenerated. At that point T6 remained in progress:
  unhappy paths and evidence of atomicity were still missing.
- **L20** (filter and seeder, 2026-11-29): the document filter uses a readable selector for
  versions with visible analyses; it searches both `analisis_documentos` and `analisis_historial`.
  The seeder `backend/scripts/seed_plantillas_ejemplo.py` creates five idempotent examples for a
  specified organization and changes the active template only when run with `--activar`. It does
  not reassign or falsify existing analyses. It was run for the `Equipo de Validacion` organization
  and created five examples without activating or deactivating templates.
- **L21** (plan and branch base, 2026-11-29): `origin/main` remains at `f76f53b`; commit `c74ce17`
  containing `docs/IMPLEMENTATION-PLAN.md` is on `origin/docs/plan-implementacion`, not on main.
  The untracked local file matches that commit and is preserved. The plan reserves ADR-54 for HU-13,
  so the filter decision is recorded as ADR-55. There were no new main commits to rebase HU-11 onto.
- **L22** (selection for analysis, 2026-11-29): the analysis screen offers active versions by
  name/version from the applicable group and retains the selection for that analysis. The backend
  validates the ID under RLS, the tenant, organization/system precedence, and active status before
  schema validation, without changing other templates' status; reanalysis continues to use the
  active version under HU-10. ADR-56 records this behavior. The seeder also accepts
  `--organizacion-id` because the local database has multiple organizations with the same name.
- **L23** (template editor, 2026-11-29): when retrieving details with no active version, the
  contract includes a representative version and history, but not standalone `instruccion`/
  `esquema` fields. The frontend parser must take those fields from the representative (`version`),
  not only from an active version; this allows an inactive template to be reviewed and edited
  without showing empty fields.
- **L24** (current status, 2026-12-02): the earlier T6 progress notes above are historical. The
  implementation and focused verification are complete: the user story was audited against code
  and tests; all 10 template integration tests passed against local Supabase, along with 12 focused
  backend unit/contract tests and 32 frontend tests. Ruff passed for the template adapter and its
  repository tests. See section 11 of `docs/HU/HU-11-EXTRACTION-TEMPLATES.md` for the verification
  evidence.
