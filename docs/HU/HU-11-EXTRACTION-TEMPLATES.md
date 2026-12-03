# HU-11 — Extraction Templates

## Header

- **HU ID:** `HU-11`
- **Date:** 2026-11-27
- **Status:** Implemented and audited on 2026-12-02. CA-01–CA-10 were checked against current code and focused tests. CA-11 was added and verified on 2026-12-03 with the guided field form.
- **Covers:** RF-11 (view and edit templates without migrating the database)
- **Related ADRs:** ADR-16 (the permission matrix lives in data), ADR-34 (editing a template creates a new version)
- **Blocks:** HU-07 (analysis uses a template), HU-10 (reanalysis uses the current template)
- **Blocked by:** HU-02 (permissions), HU-01 (session)

---

## 1. Title and description

**Title:** HU-11 — Extraction Templates

**Description:** Be able to **change what is requested from the model** without touching the code or migrating the database.

The extraction template defines the risk fields requested from the model: their names, types, whether they are required, and the extraction instruction. It is what makes the system work for one specific customer rather than another: a credit-risk customer requests different fields from an insurance customer.

Without this, changing what is extracted requires a code change, a deployment, and a new application version for all users.

This user story covers:

1. **Viewing** the active template and its version history.
2. **Editing** a template by creating a **new version**, without changing the previous one.
3. **Activating** a specific version.
4. **Validating** that the template schema can be used by the engine.

---

## 2. Scope and out of scope

### In scope

| # | Capability |
|---|---|
| 1 | List templates visible to the organization |
| 2 | View a template's details: fields, instruction, version, and whether it is active |
| 3 | Create a new template (admin) |
| 4 | Edit a template by creating a new version (admin) |
| 5 | Activate or deactivate a version |
| 6 | Validate the schema against the subset of JSON Schema supported by the engine |
| 7 | See which analyses used each version |
| 8 | Seed a generic v1 template that works from the first migration |
| 9 | Capture the fields in a guided form; the JSON Schema is generated from the rows and the raw JSON stays available as an advanced mode |

### Out of scope

| # | Out of scope | Goes in |
|---|---|---|
| 1 | **Visual editor** with drag-and-drop fields | Out of scope. The fields are captured in a guided form and the JSON Schema is generated from them; the raw JSON stays available as an advanced mode |
| 2 | Templates **per document** | Out of scope. The template belongs to the organization |
| 3 | **Analysis history** by template version | The `document_analyses` table stores `template_version`; the query already exists |
| 4 | Templates for **hosted mode** | Outside v1 (ADR-19) |
| 5 | Translating the instruction | Out of scope |

---

## 3. Blockers and dependencies

### What BLOCKS this user story

- **HU-01** (session: no administration without a JWT)
- **HU-02** (permissions: `templates.edit` determines who can edit)

### This user story BLOCKS

- **HU-07**: analysis requests the active template and builds the output schema.
- **HU-10**: reanalysis compares the original version with the current one.

---

## 4. Variables and configuration

| Parameter | Default | Note |
|---|---|---|
| `initial_version` | 1 | The first version of every template |
| `max_fields_per_template` | 30 | `[PROPOSED]` Security limit. More fields mean more tokens per chunk |
| `max_instruction_length` | 4000 | Characters. The instruction is sent with every prompt |
| `generic_seed_template_v1` | included | `[DECIDED]` Seeded in `supabase/seed.sql` (see section 6) |

### Template structure

```json
{
  "name": "Generic v1",
  "instruction": "Extract the risk fields from the document. If a field does not appear, leave it null. Do not invent values.",
  "schema": {
    "type": "object",
    "properties": {
      "risk_field_1": { "type": ["string", "null"], "description": "First risk field" },
      "risk_field_2": { "type": ["string", "null"], "description": "Second risk field" }
    },
    "required": [],
    "additionalProperties": false
  }
}
```

The schema is **JSON Schema**, not a custom format: it is what the engine understands and what Pydantic validates in the backend.

---

## 5. Assumptions

1. **Editing does not modify; it creates a version.** The previous row remains intact, with its `version`. The reason is concrete: saved analyses point to a version, and if the template were modified in place, an analysis from three months ago would be explained using rules different from those that were applied.
2. The **active version** is unique per template. A template has exactly one active version, or none.
3. An analysis stores **`template_version`**, not just `template_id`. Without the version number, the version cannot be reconstructed.
4. The **schema is validated in the backend** before it is saved. A schema with constructs the engine does not support is a save error, not a later execution failure.
5. The **instruction is sent as-is** in the prompt. It is not concatenated with document data: the instruction comes from the database, the document comes from the browser, and the prompt explicitly separates them.
6. The template belongs to **the organization**. A null `organization_id` means a system template, which everyone can view but no one can edit unless they are an admin.
7. **Deactivation is not deletion.** A deactivated template does not appear in the selector, but analyses that used it remain viewable and show their version.
8. The **model catalog** in `HU-04` and the template are different things: the template defines what is extracted; the model defines what extracts it.

---

## 6. Data model

The table already exists in `ARCHITECTURE.md`, section 5.1. This user story defines how it is used:

```
extraction_templates
  id               uuid primary key
  organization_id  uuid -> organizations(id)     -- null = system template
  name           text not null
  version          int  not null default 1
  schema          jsonb not null
  instruction      text not null
  active           boolean not null default true
  created_at        timestamptz
  deleted_at     timestamptz
```

**Versioning.** The version is a **column in the same table**, not a separate table: each edit inserts a new row with `version = previous_version + 1`, and previous rows are retained with `active = false`.

```sql
-- Only one active version per template.
create unique index extraction_templates_active_version_unique
  on extraction_templates (
    coalesce(organization_id, '00000000-0000-0000-0000-000000000000'::uuid),
    coalesce(name, '')
  )
  where active and deleted_at is null;
```

> **One row per version, not one row with a JSON of versions.** A JSON of versions
> would be more compact, but it could not be indexed, queried with a simple query such as
> "which analyses used version 3," or constrained in the database to have only one active
> version. With rows, all three are handled by a unique index.

**The v1 seed template.** `[DECIDED]` It is seeded in `supabase/seed.sql` with the generic schema from section 4, so the system can be tested end to end from the first migration, without waiting for the customer to define their fields (PP-13).

```sql
insert into extraction_templates (organization_id, name, version, schema, instruction, active)
values (
  null,
  'Generic v1',
  1,
  '{"type":"object","properties":{"risk_field_1":{"type":["string","null"],"description":"First risk field"},"risk_field_2":{"type":["string","null"],"description":"Second risk field"}},"required":[],"additionalProperties":false}'::jsonb,
  'Extract the risk fields from the document. If a field does not appear, leave it null. Do not invent values.',
  true
);
```

---

## 7. Main happy path

### 7.1 View the active template

1. The user opens the template selector, or the pipeline requests the template for analysis.
2. The frontend calls `GET /api/v1/templates`.
3. The backend returns visible templates: those belonging to the user's organization and those belonging to the system. Each includes its `version` and whether it is active.
4. For a specific template, `GET /api/v1/templates/{id}` returns the complete schema and instruction.

### 7.2 Create a template

1. The administrator opens the editor.
2. They enter the name and the instruction, and capture the fields in a guided form: for each field, the name in `snake_case`, the type (text, number, whole number, yes/no, list of text), what the model should extract, and whether it is required. The form shows the label the reader will see next to the field name, and generates the JSON Schema from the rows.
3. The form refuses a field name that every finding already carries (`key`, `title`, `description`, `evidence`, `confidence`). The pipeline wraps the schema as the `data` object of a finding, so a repeated name asks the model for something the response already has and the analysis extracts nothing. The backend applies the same rule for every client (ADR-84), so the advanced mode cannot save it either.
4. An advanced mode shows the raw JSON for a schema the form cannot represent, such as an `enum` or a nested object. While that mode is open, the JSON is the source of truth; switching back to the guided form is refused, with the reason, when the JSON cannot be read as rows.
5. The frontend calls `POST /api/v1/templates`.
6. The use case checks `templates.edit` **in the use case**.
7. The backend validates:
   - that the schema is valid JSON,
   - that the schema falls within the **subset supported by the engine** (section 6 of
     `SKILL.md`): no `oneOf`, `anyOf`, `allOf`, `if/then/else`, or `patternProperties`,
   - that there are no more than `max_fields_per_template` fields,
   - that the instruction does not exceed `max_instruction_length`.
8. The template is inserted with `version = 1` and `active = true`.
9. It responds with 201 and the resource.

### 7.3 Edit a template

1. The administrator edits an existing template, in the guided form or in the advanced mode.
2. The frontend calls `PUT /api/v1/templates/{id}` with the new schema and instruction.
3. The backend validates it as it does during creation.
4. In a transaction, the backend **deactivates** the active version and **inserts** the new version with `version = previous + 1` and `active = true`.
5. Existing analyses are **not changed**: they continue to point to the version they used.
6. It responds with 200 and the new version.

### 7.4 Activate an earlier version

1. The administrator selects an earlier version and activates it.
2. In a transaction, the backend deactivates the current active version and activates the selected one.
3. The unique index guarantees that there are not two active versions.

---

## 8. Unhappy paths

| # | Scenario | System behavior | Code |
|---|---|---|---|
| SP-01 | The user **does not have `templates.edit`** | 403 | 403 |
| SP-02 | The schema **is not valid JSON** | 422 with the parsing error | 422 |
| SP-03 | The schema uses **`oneOf` or another unsupported construct** | 422. It says **which** construct is the problem, not just "invalid" | 422 |
| SP-04 | The schema has **more fields** than the maximum | 422 | 422 |
| SP-05 | The **instruction is too long** | 422 | 422 |
| SP-06 | The template belongs to **another organization** | 404 | 404 |
| SP-07 | A **system** template (`organization_id` is null) is edited by someone who is not an admin | 403. System templates cannot be edited through the interface | 403 |
| SP-08 | A template that **does not exist** is edited | 404 | 404 |
| SP-09 | The **name already exists** in the organization | 409. The existing template can be edited instead of creating another | 409 |
| SP-10 | Two admins **edit the same template at the same time** | The second edit creates a version based on the version that existed when it was submitted. The unique active-version index resolves the conflict | 409 |
| SP-11 | The template **has no active version** | 422 when trying to analyze with it. The pipeline does not choose a version on its own | 422 |
| SP-12 | The template **in use is deactivated** | Allowed. Analyses in progress use the version they already have in memory; new ones fail with 422 until a version is activated | 200 / 422 |
| SP-13 | The schema declares a **field the envelope already carries** (`key`, `title`, `description`, `evidence`, `confidence`) at the top level | 422. It says that every finding already carries that field, so the analysis would extract nothing. A nested object may declare its own `title` | 422 |

---

## 9. Edge cases and "stupid" cases

### Edge cases

| # | Case | System behavior |
|---|---|---|
| EC-01 | The template has **version 1 and version 3**, without version 2 | Valid. Versions do not have to be consecutive: if an edit is rolled back, the number is skipped |
| EC-02 | The system template and an organization template have **the same name** | The organization template takes priority in the selector. The organization for each one is shown |
| EC-03 | A template **used by 200 analyses** is edited | All 200 continue to point to the old version. This is exactly why versioning is used |
| EC-04 | The **new version** has fewer fields than the previous one | Allowed. New analyses return less data, which is visible in the comparison |
| EC-05 | The user **does not belong to any organization** | They only see system templates. They cannot create any |
| EC-06 | The active version of a template that has only one version is **deactivated** | The template has no active version. Analysis fails with an explicit 422, not a generic error |
| EC-07 | The template has **only one field** | Valid. The schema structure imposes no minimum |

### "Stupid" cases

| # | Case | System behavior |
|---|---|---|
| CE-01 | The client sends `version = 99` when **creating** | Ignored. The server assigns the version |
| CE-02 | The client sends `active = true` when **editing** | Ignored. Editing always creates a new active version |
| CE-03 | The client sends a schema with **`{"type": "object"}` and no `properties`** | Valid. An empty schema is legitimate: it means "extract whatever the instruction requests" |
| CE-04 | The client sends an `organization_id` from **another organization** | Ignored. The organization comes from the actor's context |
| CE-05 | The client deletes the template with `DELETE` | There is no delete endpoint. It is deactivated. A template with associated analyses is never deleted |
| CE-06 | The client sends the **instruction in another language** | Accepted. The backend does not validate the instruction's language: it is content, not code |

---

## 10. Acceptance criteria

### CA-01: Editing creates a version; it does not modify one
**Given** a template at version 1
**When** it is edited
**Then** version 2 exists
**And** version 1 remains intact, with its schema and instruction
**PASS** — `backend/tests/integration/test_templates.py::test_edit_creates_immutable_version_and_keeps_only_one_active` verifies version 2 creation and unchanged version 1 data.

### CA-02: An analysis retains the version it used
**Given** an analysis made with version 3
**When** the template advances to version 4
**Then** the analysis continues to report `template_version = 1`
**And** its summary does not change
**PASS** — `backend/tests/integration/test_analysis.py::test_valid_analysis_is_fully_persisted` verifies the persisted template version; `backend/tests/integration/test_document_queries.py::test_analysis_is_retrieved_without_exposing_bucket_path` verifies analysis retrieval. Editing changes only template rows, not saved analysis rows (`029_template_active_version.sql`).

### CA-03: Only one version is active
**Given** a template with several versions
**When** it is queried
**Then** at most one version has `active = true` (zero is allowed after deactivation)
**PASS** — `backend/tests/integration/test_templates.py::test_edit_creates_immutable_version_and_keeps_only_one_active` verifies one active version after editing; the database partial unique index enforces the invariant (`supabase/migrations/029_template_active_version.sql`).

### CA-04: The schema is validated before it is saved
**Given** a schema with `oneOf`
**When** saving is attempted
**Then** the response is 422
**And** it names the unsupported construct
**And** no version is saved
**Given** a schema with a top-level field named `key`, `title`, `description`, `evidence`, or `confidence`
**When** saving is attempted
**Then** the response is 422 and says that every finding already carries that field
**And** no version is saved
**PASS** — `backend/tests/integration/test_templates.py::test_schema_error_is_not_saved_and_identifies_construction` verifies 422, identifies `oneOf`, and confirms no row was saved; `::test_reserved_field_name_is_not_saved_and_explains_why` verifies the same for a reserved field name; `backend/tests/unit/test_template_schema_validation.py` verifies the five reserved names, a name that only contains one, and that a nested object may declare its own `title`.

### CA-05: The permission is checked in the use case
**Given** a user without `templates.edit`
**When** they call `POST /api/v1/templates` through the API
**Then** the operation is denied even if the router allowed it
**PASS** — `backend/tests/integration/test_templates.py::test_user_without_permission_cannot_create_templates` verifies 403 and no persisted row; the use case checks permission before repository writes (`backend/app/application/use_cases/templates.py::CreateTemplate`).

### CA-06: Editing is atomic
**Given** a template with an active version
**When** it is edited and insertion of the new version fails
**Then** the previous version remains active
**And** no partial version remains
**PASS (transactional guarantee)** — `backend/app/adapters/supabase/templates.py` performs the version change through one `edit_template` RPC; `supabase/migrations/029_template_active_version.sql` deactivates and inserts within the same PostgreSQL function transaction. A forced insert-failure integration test is not currently present.

### CA-07: Deactivation does not break analyses
**Given** a template with associated analyses
**When** it is deactivated
**Then** all 200 analyses remain viewable and show their version
**PASS** — `backend/app/application/use_cases/templates.py::GetTemplate` includes analysis counts per retained version; `backend/tests/integration/test_reanalysis.py::test_registering_result_moves_previous_analysis_to_history` verifies template version is retained in analysis history, and `test_analysis_is_retrieved_without_exposing_bucket_path` verifies analysis remains retrievable.

### CA-08: Without an active version, analysis fails with an explanation
**Given** a template without an active version
**When** analysis is attempted with it
**Then** the response is 422 and says that the template has no active version
**PASS** — `backend/tests/integration/test_templates.py::test_deactivating_version_makes_active_query_return_error` verifies an explanatory 422 when no active version exists.

### CA-09: The seed template exists from the first migration
**Given** a newly migrated database with the seed
**When** templates are listed
**Then** the generic v1 template is available and active
**PASS** — `backend/tests/integration/test_templates.py::test_list_includes_active_seed_template` verifies the active Generic v1 seed; `backend/tests/unit/test_seed_sample_templates.py` checks seed contracts.

### CA-10: The name is unique per organization
**Given** a template named "Risk v1" in the organization
**When** another template with the same name is created
**Then** the response is 409
**PASS** — `backend/tests/integration/test_templates.py::test_duplicate_name_in_organization_returns_409` verifies 409 and the `duplicate_template` error code.

### CA-11: The fields are captured without writing JSON
**Given** an administrator creating or editing a template
**When** the editor opens
**Then** the guided form is the default mode, asks for the field name, type, description, and whether the field is required, and sends the schema generated from the rows
**And** the raw JSON stays available as an advanced mode, where the JSON is the source of truth
**And** switching back to the guided form is refused, with the reason, when the JSON cannot be read as rows
**And** a field name that every finding already carries is refused, so a template that cannot be analyzed is not saved
**And** the limits of the name, the instruction, and the number of fields are shown on the field instead of a 422 after saving
**PASS** — `frontend/src/views/TemplateEditorView.spec.ts` ("the guided form" and "switching between the two modes") and `frontend/src/shared/templateFields.spec.ts` verify the generated schema, the label shown next to the field name, the five types, the per-row errors, the reserved names, the limits, and the strict mode switch.

## 11. Focused verification (2026-12-02)

- Backend: `tests/unit/test_template_repository.py`, `test_template_http_contract.py`, `test_seed_sample_templates.py`, and `test_historical_template_filter.py` — **12 passed**; `tests/integration/test_templates.py` — **10 passed** against local Supabase. Database not reset.
- Frontend: `TemplatesView.spec.ts`, `TemplateEditorView.spec.ts`, and `templates.spec.ts` — **32 passed**.
- Ruff passed for `app/adapters/supabase/templates.py` and `tests/unit/test_template_repository.py`.

### 11.1 Verification after the guided form and the corrected seeder (2026-12-03)

- Frontend: `src/views/TemplateEditorView.spec.ts` — **27 passed**; `src/shared/templateFields.spec.ts` — **43 passed**; full suite `npm run test` — **502 passed in 68 files**; `typecheck` clean; `lint` with 0 errors and 9 warnings; `verify:design` with 154 files reviewed and no violations; `build` succeeded.
- Backend: `tests/unit/test_seed_sample_templates.py` — **7 passed**; `tests/unit/test_repair_sample_templates.py` — **16 passed**; `tests/unit/test_template_schema_validation.py` — **11 passed**; `tests/integration/test_templates.py` — **11 passed** against local Supabase; full suite `uv run pytest -q` — **449 passed, 158 skipped**; `ruff check .` and `ruff format --check .` clean.
- `seed_sample_templates.py` was run against **local** Supabase on 2026-12-03, at the user's request, to validate the corrected templates: it created the five examples and activated `Vulnerability report v1`. `repair_sample_templates.py` has not been run against any database; its `--dry-run` reports the same decisions without writing anything.
