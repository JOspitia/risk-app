# HU-04 — AI Engine Configuration

## Header

- **HU ID:** `HU-04`
- **Date:** 2026-11-27
- **Status:** Complete; acceptance criteria verified on 2026-12-02.
- **Covers:** RF-02 (configure the engine per user or organization), RF-20 (choose and configure the model from a panel)
- **Related ADRs:** ADR-16 (default model and settings panel), ADR-08 (derived chunk size), ADR-06 (browser-based engine)
- **Blocks:** HU-05 (compatibility and download), HU-07 (analysis)
- **Blocked by:** HU-01 (session), HU-02 (permissions)

---

## 1. Title and description

**Title:** HU-04 — AI Engine Configuration

**Description:** Allow each person, before analyzing a document, to **choose which model to
use and adjust its parameters**, and save that choice so they do not have to repeat it.

Configuration has two scopes: **per user** (my preference) and **per organization** (the
team policy). When both exist, the user setting takes precedence: the typical case of "my
team analyzes with X, but I prefer to use Y."

The parameters controlled by the user are the model, chunk size, overlap, context window,
temperature, and execution mode.

**Chunk size is not entered manually.** It is a value **derived** from the model's context
window, and the interface displays it as such. A user entering "10 pages" for a 4K model
causes a silent error that appears as "the model returns garbage."

---

## 2. Scope and out of scope

### In scope

| # | Capability |
|---|---|
| 1 | View the effective engine configuration (user + organization + defaults) |
| 2 | Save configuration per user |
| 3 | Save configuration per organization (permission `model_configuration.edit`) |
| 4 | Choose a model from the list available in the browser |
| 5 | View the derived chunk size and its rationale |
| 6 | Adjust temperature, context window, and overlap |
| 7 | Detect device capability and suggest a model |

### Out of scope

| # | Out of scope | Covered by |
|---|---|---|
| 1 | Download the model to the device | HU-05 |
| 2 | Run an analysis with the configuration | HU-07 |
| 3 | Model server configuration | Out of scope (there is no server in v1) |
| 4 | Named saved configuration profiles | `[PENDING]` |
| 5 | Adjust the extraction template | HU-09 |

---

## 3. Blockers and dependencies

### What BLOCKS this user story

- **HU-01** (session): configuration is per authenticated user.
- **HU-02** (permissions): `model_configuration.edit` distinguishes the organization scope.

### This user story BLOCKS

- **HU-05**: the configuration determines which model is downloaded.
- **HU-07**: analysis uses these parameters.

---

## 4. Variables and configuration

### Per-model parameters

Configuration stores the **model**, and the remaining default parameters are derived from it.
The canonical model catalog lives in the backend; the browser requests and displays it, while
the backend validates the submitted model.

**The supported browser models are listed in section 5.4 of `PRODUCT-CONTEXT.md`.** The backend
catalog also contains `deepseek-chat`, a temporary opt-in cloud-test model; it is not a private
browser model and must not be used with confidential documents.

| Model | Estimated VRAM | Window | Notes |
|---|---|---|---|
| `gemma3-1b-it-q4f16_1-MLC` | 711 MB | 4K | Lightest |
| `Llama-3.2-1B-Instruct-q4f16_1-MLC` | 879 MB | 4K | Devices with little VRAM |
| `Qwen3-0.6B-q4f16_1-MLC` | 1.4 GB | 4K | Thinking mode: generates extra tokens |
| `Qwen3.5-0.8B-q4f16_1-MLC` | 1.6 GB | 4K | |
| `gemma-2-2b-it-q4f16_1-MLC` | 1.9 GB | 4K | |
| `Qwen3-1.7B-q4f16_1-MLC` | 2.0 GB | 4K | Thinking mode: not recommended for extraction |
| `Llama-3.2-3B-Instruct-q4f16_1-MLC` | 2.2 GB | 4K | Good balance |
| `gemma-4-E2B-it-q4f16_1-MLC` | 3.3 GB | 4K | Requires `shader-f16` |
| `Qwen3-4B-q4f16_1-MLC` | 3.4 GB | 4K | Thinking mode: increases latency |
| `Phi-4-mini-instruct-q4f16_1-MLC` | 3.4 GB | 4K | Strong at structured extraction |

**The recommended models for structured extraction** are `Phi-4-mini-instruct` and
`Llama-3.2-3B-Instruct`. The Qwen family includes *thinking* mode: it generates reasoning
tokens that consume context and slow extraction without helping with a fixed schema.
`gemma-4-E2B` is the only model requiring `shader-f16`: verify device support before
suggesting it (HU-05).

### Editable parameters

| Parameter | Default | Range | Note |
|---|---|---|---|
| `model` | the model suggested by detection | catalog | |
| `execution_mode` | `browser_local` | `browser_local` | The only value in v1 |
| `context_window` | the model's | 2048 to the model's | Validated against the model |
| `chunk_size_pages` | **derived** | 1 to 20 | **Calculated, not freely set** |
| `overlap_pages` | 1 | 0 to `chunk_size_pages - 1` | Consumes context |
| `temperature` | 0.10 | 0.0 to 1.0 | Low for risk analysis |

### Environment variables

| Variable | Default | Note |
|---|---|---|
| `AVAILABLE_MODELS` | Empty (all catalog models) | Restricts the catalog when set |
| `MAX_TEMPERATURE` | `1.0` | Maximum accepted temperature |

---

## 5. Assumptions

1. **User** configuration overrides **organization** configuration, which in turn overrides
   system defaults. Precedence: `user > organization > default`.
2. `chunk_size_pages` **is calculated**, not entered. The interface displays it as a
   result. Exposing an editable field would be a pending decision, not a default.
3. `tokens_per_page` (~600 to 900) is an **estimate** to be calibrated with real
   documents. `[PENDING]` Measure using the reference PDF.
4. The **context window belongs to the model**. Changing models changes the window and,
   therefore, the derived chunk size.
5. **Low temperature** (0.1) is the default for risk analysis: the LLM must extract, not
   invent.
6. Models with **thinking mode** (Qwen3, Qwen3.5) generate reasoning tokens that consume
   context and slow extraction without helping with a fixed schema. The interface warns
   about this instead of hiding it.
7. The **organization scope** can be edited by anyone with `model_configuration.edit`; that
   permission applies to the organization scope, not the personal scope.
8. Configuration takes effect **without redeployment**: it lives in the database and is
   read on every request.
9. Capability detection is a **suggestion**, not a requirement: the user can choose another
   model. `[PROPOSED]` Unless the device does not support it at all, in which case the
   selected model cannot be downloaded and the UI explains why.

---

## 6. Data model

The table is `model_configurations`.

```
id                   uuid primary key default gen_random_uuid()
user_id              uuid references auth.users(id) on delete cascade
organization_id      uuid references organizations(id)
scope                 text not null       -- user | organization
model                 text not null
execution_mode        text not null       -- browser_local | python_server
chunk_size_pages      int not null default 3
overlap_pages         int not null default 1
context_window        int not null default 4096
temperature           numeric(3,2) not null default 0.10
updated_at           timestamptz not null default now()
deleted_at           timestamptz
```

**Constraint:** exactly one scope per row. A `user`-scope row has `user_id` and no
`organization_id`; an `organization`-scope row has the reverse. Enforced by `CHECK`.

**Partial unique indexes per scope:**

```sql
create unique index model_configurations_user_unique
  on model_configurations (user_id)
  where scope = 'user';

create unique index model_configurations_organization_unique
  on model_configurations (organization_id)
  where scope = 'organization';
```

One user cannot have two personal configurations: the second write updates the first.

---

## 7. Main happy path

### 7.1 Open the settings panel

1. The user opens "AI Engine Settings."
2. The UI calls `GET /api/v1/configuration/model`.
3. The backend resolves the effective configuration using the precedence
   `user > organization > default`.
4. It responds with the configuration **and its source**:

```json
{
  "success": true,
  "message": "OK",
  "data": {
    "model": "Phi-4-mini-instruct-q4f16_1-MLC",
    "model_source": "user",
    "execution_mode": "browser_local",
    "context_window": 4096,
    "chunk_size_pages": 3,
    "chunk_size_pages_derived": true,
    "overlap_pages": 1,
    "temperature": 0.10,
    "suggested_model": "Llama-3.2-3B-Instruct-q4f16_1-MLC",
    "can_use_suggested": false
  },
  "errors": null,
  "timestamp": "2026-11-27T14:00:00Z"
}
```

5. The UI displays the model selector, sliders, and derived chunk value.

### 7.2 Change the model

1. The user chooses another model from the selector.
2. The UI **immediately recalculates** the derived chunk size and displays it: "With this
   model: 3 pages per chunk."
3. The UI warns if the model may not fit on the device: "This model needs 3.4 GB of VRAM and
   your device reports 2.1 GB. You can try it, but it will probably fail."
4. The user saves.
5. The UI calls `PUT /api/v1/configuration/model`.
6. The backend validates the model against the catalog, validates the ranges, **recalculates**
   the chunk size, and saves.
7. It responds with 200 and the effective configuration.

### 7.3 Save the organization configuration

1. A user with `model_configuration.edit` selects the "Organization" scope in the panel.
2. Changes affect all organization members.
3. The UI requests explicit confirmation before saving.
4. The backend checks the permission, saves the `organization`-scope row, and records the
   change in the audit log: **which parameter, previous value, new value, and who**.

### 7.4 Automatic suggestion

1. The user visits for the first time.
2. The frontend detects device capability (`navigator.gpu`, and GPU memory when exposed by
   the browser).
3. It compares that with the estimated VRAM for each catalog model.
4. It proposes the largest model that fits with some headroom.
5. The suggestion is **not applied automatically**: it is displayed as a suggestion, and the
   user decides.

---

## 8. Error paths

| # | Scenario | System behavior | Code |
|---|---|---|---|
| SP-01 | The actor lacks `model_configuration.edit` | Cannot save at organization scope. Can save at user scope | 403 |
| SP-02 | The submitted model is absent from the catalog | 422. **Nothing** is saved | 422 |
| SP-03 | The model exists but may not fit on the device | Saved with a visible warning. **Not** an error: browser VRAM detection is approximate | 200 |
| SP-04 | `temperature` is out of range | 422 | 422 |
| SP-05 | `overlap_pages` is greater than or equal to `chunk_size_pages` | 422. Chunking would fail at runtime | 422 |
| SP-06 | `context_window` exceeds the model's window | 422. The model cannot respond with a window it does not have | 422 |
| SP-07 | The user has no saved configuration | Defaults are returned with `model_source = default` | 200 |
| SP-08 | The model was removed from the catalog in a new version | The backend rejects it when saving, but the saved configuration remains **valid for reading**. The response sets `model_available` to `false` | 200 / 422 |
| SP-09 | The user belongs to two organizations | The organization in the active context is used (PP-01) | 200 |

---

## 9. Edge cases and "dumb" cases

### Edge cases

| # | Case | System behavior |
|---|---|---|
| EC-01 | The selected model has a 4K window and the calculated chunk is 1 page | Valid. This is correct for very dense documents |
| EC-02 | Overlap is 0 | Allowed. Without overlap, a risk at a chunk boundary may be lost. The UI warns about this |
| EC-03 | Temperature is 0 | Allowed. This is the most conservative value for extraction |
| EC-04 | The device does not report VRAM (the browser does not expose it) | The suggested model cannot be calculated. The default is offered and the user is asked to choose manually |
| EC-05 | User and organization configurations specify different models | The user setting wins. The response states the source of each value (`model_source`) |
| EC-06 | The user deletes their personal configuration | The organization setting takes effect again. Deletion is explicit, not a silent fallback |
| EC-07 | The organization changes its default model | Affects users without personal configuration. Users with their own setting are unaffected |

### "Dumb" cases

| # | Case | System behavior |
|---|---|---|
| CE-01 | The client sends `chunk_size_pages: 10` with a 4K model | The value is **ignored** and recalculated. A value that does not fit the window is the system's hardest error to diagnose |
| CE-02 | The client sends `context_window: 200000` with a 4K model | 422 |
| CE-03 | The client sends `model: "../../etc/passwd"` | 422. The model is validated against a closed list, not interpolated into anything |
| CE-04 | The client sends `scope: "organization"` without the required permission | 403. Scope is determined by permission, not the body |
| CE-05 | The client sends another person's `user_id` | Rejected as an unknown field; configuration is always saved for the actor |
| CE-06 | The client sends `temperature: "high"` | 422. It must be a number, not a word |
| CE-07 | `overlap_pages` is negative | 422 |
| CE-08 | The client sends `execution_mode: "python_server"` | 422 in v1. There is no model server, so that value does not describe anything real |

---

## 10. Acceptance criteria

### CA-01: Effective configuration
**Given** a user with user and organization configurations
**When** they request `GET /api/v1/configuration/model`
**Then** it responds 200 with the user configuration applied
**And** the `model_source` field indicates the source of the selected model
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/unit/test_model_configuration.py::TestEffectiveConfiguration::test_user_configuration_overrides_organization_configuration` verifies the user's model takes precedence and reports `user`.

### CA-02: Chunk size is calculated, not entered
**Given** a model with a 4K window
**When** configuration is saved
**Then** the saved `chunk_size_pages` is the derived value, **not** the one sent by the
client
**And** the backend rejects an incompatible `context_window` with 422
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/unit/test_model_configuration.py::TestChunkSize::test_chunk_size_is_derived_not_supplied_by_client` and `::test_context_window_incompatible_with_model_returns_422` verify the derived value is saved and incompatible windows are rejected without writes.

### CA-03: The model is validated against the catalog
**Given** a nonexistent model
**When** configuration is saved
**Then** it responds 422 and nothing is saved
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/unit/test_model_configuration.py::TestSaveValidation::test_missing_model_returns_422_without_saving` verifies 422 `unknown_model` and no write.

### CA-04: Precedence is correct
**Given** a user with personal and organization configurations
**When** they delete their personal configuration
**Then** the next read returns the organization configuration
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/unit/test_model_configuration.py::TestOrganizationScope::test_deleting_personal_configuration_preserves_organization_configuration` verifies the organization model applies after personal deletion.

### CA-05: Organization scope requires permission
**Given** a user without `model_configuration.edit`
**When** they try to save at organization scope
**Then** it responds 403
**And** their personal configuration is **not** affected
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/unit/test_model_configuration.py::TestOrganizationScope::test_organization_scope_requires_permission` verifies 403 `forbidden` without changing the personal setting; `backend/tests/integration/test_model_configuration.py::test_organization_scope_requires_permission` verifies the same against local Supabase.

### CA-06: The suggestion is not applied automatically
**Given** a new user
**When** they visit for the first time
**Then** the system suggests a model based on device capability
**And** does **not** save that model without user confirmation
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/unit/test_model_configuration.py::TestSuggestionAndDevice::test_suggestion_is_not_saved_automatically` and `frontend/src/views/ModelConfigView.spec.ts` ("suggests a device model without applying it automatically") verify that the suggestion is displayed but not saved or selected automatically.

### CA-07: VRAM detection is a suggestion
**Given** a model that may not fit on the device
**When** it is selected
**Then** the UI warns with the specific amount
**And** saving does **not** fail
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `frontend/src/views/ModelConfigView.spec.ts` ("warns with the memory estimate without blocking save") verifies the displayed estimate and enabled save action; `backend/tests/unit/test_model_configuration.py::TestSuggestionAndDevice::test_model_that_does_not_fit_device_is_saved` verifies saving is not rejected.

### CA-08: Defaults apply when no configuration exists
**Given** a user without any configuration
**When** they request the configuration
**Then** it responds 200 with the defaults and `model_source = default`
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/unit/test_model_configuration.py::TestEffectiveConfiguration::test_missing_configuration_returns_defaults` verifies the default model, 4096-token window, 3-page chunk, and 0.10 temperature.

### CA-09: Apply changes without redeployment
**Given** a saved configuration
**When** the user changes it
**Then** the next analysis uses the new values without restarting anything
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/unit/test_model_configuration.py::TestSavedConfigurationAndAudit::test_saved_configuration_applies_without_restart` verifies the next read returns the new model and temperature.

### CA-10: Organization changes are audited
**Given** an organization-level model change
**When** the audit log is queried
**Then** an entry exists with the parameter, previous value, new value, and actor
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/unit/test_model_configuration.py::TestSavedConfigurationAndAudit::test_organization_change_is_audited` verifies the actor, scope, and previous/new model values.

### CA-11: Server mode does not exist in v1
**Given** a client that sends `execution_mode = python_server`
**When** configuration is saved
**Then** it responds 422
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/unit/test_model_configuration.py::TestSaveValidation::test_server_mode_does_not_exist` verifies 422 `invalid_execution_mode` and no write.

---

## 11. What was implemented and the decisions made

This section was written by the implementation (2026-11-28). It is not normative: it records
**how** each part ended up and **where** it differed from the specification.

### 11.1 The model catalog lives in the backend, not the browser

Section 4 says "The model catalog lives in the frontend (the WebLLM models), but **the
backend validates** that the submitted model exists." The catalog was implemented **in the backend**
(`backend/app/domain/entities/model_engine.py`), with each model's context window, estimated VRAM,
and status.

The reason: the backend **calculates chunk size** (CA-02), and the calculation needs the
model's context window. If the catalog lived in the browser, the backend would need another
way to access it, and the two copies could diverge.

The browser **requests and displays it**: `GET /api/v1/configuration/models`. It
compares the list with the device capability it detects (WebGPU): the browser suggests, the
backend validates (SP-02).

### 11.2 `model_configuration.edit` is the team policy permission

SP-01 says an actor without `model_configuration.edit` cannot save at organization scope but **can**
at user scope, and assumption 7 says that permission "applies to organization scope, not
personal scope." That is what was implemented.

Migration 007 required `model_configuration.edit` for **both** write policies, while the insert
policy required **nothing** for organization scope: anyone could insert the team policy.
Migration 016 fixes both issues:

- **Personal preference** belongs to each person: it requires no permission (other than
  `model_configuration.view`, which is required to view the configuration).
- **Team policy** requires `model_configuration.edit`, and the database checks it again in the
  RPC function because the functions are `security definer` and RLS does not apply to them.

**A data question remains, not a code question.** The matrix in migration 003 grants
`model_configuration.edit` to the `analyst` role, and the matrix in `ARCHITECTURE.md` 5.5 says
"yes (own)" for the analyst. Under the SP-01 rule, an analyst can change **the team policy**.
If only an administrator should be able to do so, the **matrix** (which lives in data) must
be changed. This is recorded in `docs/PENDING-DECISIONS.md` (PP-21).

### 11.3 The unique index and deletion

Section 6 requires a partial unique index per scope. Migration 016 creates both indexes.

Deleting personal configuration is a **hard delete**, not a soft delete: a soft-deleted row
would still occupy the unique index, and the user could not save their configuration again
(CA-04). It is the only thing hard-deleted in the project, deliberately: a preference is not
a document.

Writes use the **RPC** (`save_model_configuration`), not two requests: inserting or updating
the same row must be **one atomic operation**, because the unique index guarantees that no
one has two personal configurations (`SKILL.md` 6.1).

### 11.4 `chunk_size_pages` is received and ignored; `user_id` yields 422

CE-01 says the client's `chunk_size_pages` is **ignored** and recalculated. CA-02 asks
for the same. The field **exists** in the request body and the backend ignores it, allowing
a screen that displays it to submit it without breaking the contract.

CE-05, however, says another person's `user_id` is "ignored." The API body uses
`extra = "forbid"` (`SKILL.md` 1.3, a deliberate project decision), so sending it yields
**422**; it is not an ignored field. The requested outcome is still achieved: configuration
is always saved for the actor because the use case gets `user_id` from the context, never
from the body.

### 11.5 The chunk-size formula

`SKILL.md` 10.2.3 defines `calculate_pages_per_chunk(context_window, reserved_tokens,
tokens_per_page)`, and `SKILL.md` 10.2 says `tokens_per_page` "lives in the database, not
in code." This story's data model (section 6) **does not have that column**, so the value is a
domain constant: **900** tokens per page (the upper end of assumption 3's 600-900 range) and
**1200** reserved tokens (the instruction, schema, and output, from `docs/PRODUCT-CONTEXT.md` 5.5).
A 4096 window yields **3 pages per chunk**, the documented default.

The same formula is in the browser (`frontend/src/services/chunkSize.ts`), so the screen
can display the result immediately when the model changes (7.2). **The backend is authoritative**:
what is saved is what the backend calculates. Both copies must use the same numbers.

This is option **A** (duplicated code and golden cases) from **PP-14**, which was already open
for the chunking algorithm: the chunk-size formula is the same calculation and follows the
same discipline.

Calibrating `tokens_per_page` with real documents remains `[PENDING]`.

### 11.6 VRAM detection is an estimate, and we say so

WebGPU **does not expose** the card's VRAM: there is no API for it. What is available is an
adapter and, in some browsers, system memory (`navigator.deviceMemory`). The number shown by
the interface comes from that, with a margin for the context-window cache.

Therefore, detection **cannot be an error** (SP-03): it is a suggestion. When the browser
reports nothing, there is no suggestion: the default is offered and the user is asked to
choose manually (EC-04).

### 11.7 What `suggested_model` and `can_use_suggested` mean

The response includes both because the user story requests them in the example in 7.1.
`suggested_model` is the model the system proposes by default (the best balance between
capability and VRAM), and `can_use_suggested` indicates whether that model is still
available in the current catalog.

The browser calculates the **device suggestion**, because it detects device capability: the
backend does not know how much VRAM the machine has. When the browser can detect it, its
suggestion **replaces** the server's suggestion on screen; when it cannot (EC-04), the
server's suggestion is offered.

### 11.8 The `Slider` component

Temperature, context window, and overlap are adjusted with a range control:
`frontend/src/components/Slider.vue`. **It was not in the inventory in
`docs/FRONTEND-ARCHITECTURE.md`**, and that document was not changed in this user story. The
component uses the theme tokens (label above, 32 px control, monospace value, always-visible
error), and `npm run build` runs the design verifier and accepts it.

### 11.9 Coverage: which test covers each criterion and path

| Criterion / path | Test |
|---|---|
| CA-01 | `backend/tests/unit/test_model_configuration.py::TestEffectiveConfiguration::test_user_configuration_overrides_organization_configuration` |
| CA-02 | `...::TestChunkSize::test_chunk_size_is_derived_not_supplied_by_client` and `::test_context_window_incompatible_with_model_returns_422` |
| CA-03 | `...::TestSaveValidation::test_missing_model_returns_422_without_saving` |
| CA-04 | `...::TestOrganizationScope::test_deleting_personal_configuration_preserves_organization_configuration` |
| CA-05 | `...::TestOrganizationScope::test_organization_scope_requires_permission` and `backend/tests/integration/test_model_configuration.py::test_organization_scope_requires_permission` |
| CA-06 | `...::TestSuggestionAndDevice::test_suggestion_is_not_saved_automatically` and `frontend/src/views/ModelConfigView.spec.ts` ("suggests a device model without applying it automatically") |
| CA-07 | `frontend/src/views/ModelConfigView.spec.ts` ("warns with the memory estimate without blocking save") and `...::TestSuggestionAndDevice::test_model_that_does_not_fit_device_is_saved` |
| CA-08 | `...::TestEffectiveConfiguration::test_missing_configuration_returns_defaults` |
| CA-09 | `...::TestSavedConfigurationAndAudit::test_saved_configuration_applies_without_restart` |
| CA-10 | `...::TestSavedConfigurationAndAudit::test_organization_change_is_audited` |
| CA-11 | `...::TestSaveValidation::test_server_mode_does_not_exist` |
| SP-01 | Same as CA-05: 403 for organization scope, 200 for user scope |
| SP-02 | Same as CA-03 |
| SP-03 | Same as CA-07 |
| SP-04 | `...::TestSaveValidation::test_temperature_out_of_range_returns_422` |
| SP-05 | `...::TestSaveValidation::test_overlap_larger_than_chunk_returns_422` |
| SP-06 | Same as CA-02: `::test_context_window_incompatible_with_model_returns_422` |
| SP-07 | Same as CA-08 |
| SP-08 | `...::TestRetiredModel::test_retired_model_remains_readable_but_cannot_be_saved` |
| SP-09 | `...::TestOrganizationScope::test_active_context_organization_is_used` |

The paths that belong to **the browser** (the numeric warning, device suggestion, and the
fact that it is not applied automatically) are tested in the frontend; those that belong to
**the database** (the unique index and RPC function permission) are tested against local
Supabase.

HU-04 verification on 2026-12-02: all 16 focused backend unit tests and both local Supabase
integration tests passed. The focused frontend suite passed 22 tests across the model store,
configuration view, device capability, download display, and download store. Frontend
type-checking also passed. The store test verifies the public API receives the English
`user` scope and `browser_local` execution mode.

### 11.10 Endpoints

| Endpoint | What it does |
|---|---|
| `GET /api/v1/configuration/model` | Effective configuration with `model_source`; `scope` (`user` or `organization`) reads a specific scope |
| `GET /api/v1/configuration/models` | Model catalog with each model's estimated VRAM |
| `PUT /api/v1/configuration/model` | Saves to the requested scope |
| `DELETE /api/v1/configuration/model` | Deletes the personal configuration and returns the one that takes effect |
