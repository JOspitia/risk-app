# HU-10 — Reanalysis with the Current Template

## Header

- **HU ID:** `HU-10`
- **Date:** 2026-11-28
- **Status:** Automated acceptance criteria verified on 2026-12-02; manual browser verification remains outstanding. Do not formally close the story yet.
- **Covers:** RF-24 (reanalyze an archived document when the template changes, without requesting the file again)
- **Related ADRs:** ADR-20 (documents are archived in private Supabase Storage and uploaded directly from the browser), ADR-25 (analysis results are delivered through a DTO), ADR-26 (reanalysis has its own endpoint and the file travels from the bucket to the browser), ADR-14 (tracking in the `jobs` table)
- **Resolved open decisions:** DP-13 (what happens to results when the template changes) — closed: **documents are retained** (ADR-20)
- **Blocks:** none
- **Blocked by:** HU-04 (engine configuration), HU-05 (model downloaded), HU-06 (document archived), HU-07 (analysis pipeline), HU-08 (job tracking)

---

## 1. Title and description

**Title:** HU-10 — Reanalysis with the Current Template

**Description:** The extraction template changes. The document **remains archived**. The
user wants to analyze it again with the new template **without having to find the file
on their computer again**.

This HU closes DP-13, which was open precisely because of this question: what to do with
results when the template changes. The decision was to **retain documents** (ADR-20),
and that decision is what makes this HU possible.

Reanalysis is a **new analysis**, not an edit of the previous one:

- The previous result **is retained**. It is the history of what was found with the old
  template.
- The new result **references the template version that was used**.
- Both can be viewed separately.

---

## 2. Scope and out of scope

### In scope

| # | Capability |
|---|---|
| 1 | Request reanalysis of an archived document from its detail view |
| 2 | Detect that the active template **changed** since the original analysis |
| 3 | Download the file from private storage, **in the browser** |
| 4 | Rerun the complete pipeline with the current template |
| 5 | Retain the previous analysis and reference the new one |
| 6 | Report reanalysis as another job, with its own progress |
| 7 | Mark the document with the current template version |

### Out of scope

| # | Out of scope | Goes in |
|---|---|---|
| 1 | Reanalyze **on the server** | Out of v1 (ADR-19). The pipeline runs in the browser |
| 2 | Compare the old result with the new one | Out of v1. Both analyses remain available |
| 3 | Version the **document** (upload a corrected PDF version) | Out of scope. This is a separate HU |
| 4 | Reanalyze a **document that is not archived** | Out of scope: if it is on the device, the user reanalyzes it from the file |
| 5 | Reanalyze **multiple documents** at once | Out of scope. The client queue (HU-08) processes them in order, but reanalysis is requested one at a time |
| 6 | Notify by email when reanalysis finishes | Out of scope |

---

## 3. Blockers and dependencies

### What BLOCKS this HU

- **HU-04** (engine configuration: reanalysis uses the current configuration)
- **HU-05** (model downloaded: no analysis without a model)
- **HU-06** (document archived in the private bucket)
- **HU-07** (pipeline to rerun)
- **HU-08** (reanalysis is a job with progress)

### This HU BLOCKS

- none. This is the last HU in the cycle.

---

## 4. Variables and configuration

| Parameter | Default | Note |
|---|---|---|
| `allow_reanalysis` | true | Organization-level switch. `[PROPOSED]` The customer may want reanalysis restricted to an admin. **Assumption applied:** no switch; the `documents.analyze` permission is sufficient |
| `maximum_analysis_versions` | unlimited | `[PROPOSED]` A cap prevents the table from growing. **Assumption applied:** no cap |
| `compare_with_previous` | true | Reanalysis compares the result with the previous one and warns if the number of detected fields **decreased**. **Assumption applied:** enabled |
| `maximum_reanalyses_per_day` | `[PENDING]` | Depends on usage. Not defined without knowing the customer. **Assumption applied:** unlimited, so **SP-11 (429) does not apply** until the customer defines it |

### What is a detected field

The comparison needs to count the fields detected by the analysis, and this story does not
define them: the customer defines the specific fields (PP-13). The implemented assumption
is:

> **Detected fields** in an analysis = the number of distinct `data` keys (the fields
> defined by the template) that appear with a non-`null` value in at least one risk
> in the analysis.

This can be counted with the current generic template and explains the warning in plain
language. With the generic template the count is zero, and the warning will appear when the
customer defines the fields.

### Which template is used

Reanalysis uses **the template active when it is requested**, not the one used in the
original analysis. The `template_id` parameter is optional: if it is not sent, the
organization's active template is used.

---

## 5. Assumptions

1. **The file is in private storage**, not on the user's disk. If the document was never
   archived, **there is no reanalysis**: the file must be uploaded again.
2. The **file download happens in the browser**, from the private bucket to the user's
   device, and back to the pipeline. The PDF **never passes through the backend function**:
   not when downloading it, nor when processing it.
3. The **previous analysis is retained intact**. Reanalysis does **not** overwrite it.
4. `document_analyses.document_id` is `unique`. A document has **one** persisted
   analysis. Therefore, reanalysis does **not** insert a new row in that table: it **updates**
   the existing row and saves the previous result in the history.
5. The **previous analysis is retained in a history table** (`analysis_history`),
   with the template version and date. Without this, “do not overwrite” would be a promise
   without storage.
6. Reanalysis **uses the current engine**. If the model changed since the original analysis,
   the result may differ because of the model, not only the template. Therefore, the history
   also stores the model used.
7. The comparison with the previous analysis is **informational**: it warns that the number
   of findings decreased, but it does **not block** or **revert**. The user decides what to
   do with the document.
8. Reanalysis **starts a new job** with `type = 'reanalysis'`. The previous job is untouched.
9. The **document status** changes to `in_progress` during reanalysis and returns to
   `completed` when finished. The document status does not distinguish “analyzed for the
   first time” from “reanalyzed”: it is what appears in the list.
10. The template is referenced by **version**, not only by ID. An edited template is a new
    version.

---

## 6. Data model

### Current analysis in `document_analyses`

There is still **one current analysis per document**: the `unique` constraint on
`document_id` **remains**. What changes is that, on reanalysis, the previous analysis
**is moved** to a history table instead of being overwritten:

The current table keeps one row per document through `document_id UNIQUE`. Its previous row
is moved to `analysis_history` when reanalysis succeeds.

And the history table is added:

```
analysis_history
  id                uuid primary key
  document_id       uuid -> documents(id) on delete cascade
  user_id           uuid -> auth.users(id)
  template_id       uuid -> extraction_templates(id)
  template_version int
  model             text          -- model used in that analysis
  executive_summary text
  risks             jsonb
  summaries         jsonb
  replaced_by       uuid -> document_analyses(id)   -- ID of the analysis that replaced it
  created_at        timestamptz
```

> The name of the field pointing to the analysis that replaced the previous one is
> documented here with a provisional name. `[PENDING]` Define the final name in the migration.

**Reanalysis is a transaction with two moves:** the current analysis moves to
history, and the new one takes its place. If either fails, both are rolled back.

**Rejected alternative:** retain both analyses in `document_analyses` with an
`is_current boolean` field. It is simpler to write, but requires **relaxing the `unique`**
constraint and makes “the document's analysis” an ambiguous query. A separate table does not
require changing the constraint and gives the history its own structure. `[PENDING]` The final
decision is closed in the migration.

**The reanalysis job** uses the same model:

```
jobs
  type = 'reanalysis'
  document_id -> the same document
```

---

## 7. Main happy path

### 7.1 Detect that the template changed

1. The user opens the detail view of an archived document.
2. The detail view shows the template used in the original analysis (`template_version`)
   and the organization's **active version** of the template.
3. The UI queries `GET /api/v1/documents/{document_id}/reanalysis` for eligibility.
4. If the template versions differ, the UI offers **“Reanalyze with the current template”**.
5. If they are the same, the action is **not** offered: there is nothing to update.

The status endpoint returns English reason codes: `document_not_archived`,
`document_in_progress`, `active_template_not_found`, `document_without_analysis`, and
`template_unchanged`. The frontend maps these codes to explanatory display text.

### 7.2 Request reanalysis

1. The user clicks the action.
2. The frontend calls `POST /api/v1/documents/{document_id}/reanalysis`.
3. In the use case, the backend:
    - checks the `documents.analyze` permission **in the use case**,
    - checks that the document is archived (`storage_path` is not null): if not, 409,
   - checks that the document is `completed`: if it is in progress, 409,
   - checks that the template version **changed** since the original analysis: if it did
     not change, 409 with the reason,
   - checks the reanalysis limit, if there is one,
    - opens a job with `type = 'reanalysis'` and returns `job_id`.
4. The UI shows the progress panel (HU-08).

### 7.3 Bring the file into the browser

1. The frontend requests the signed URL: `GET /api/v1/documents/{document_id}/download`.
2. The browser **downloads the PDF** directly from the private bucket.
3. The PDF lives in browser memory. **It is not uploaded to the backend.**
4. The frontend passes it to the Web Worker, which repeats ETL (HU-07).

### 7.4 Reanalyze

1. The pipeline runs exactly as it did in the original analysis:
   - text is extracted with `pdf.js`,
   - it is split into chunks using the size derived from the **current** context window,
   - Map and Reduce run with the **current template**,
   - activities are reported to the job.
2. The backend receives the results through the registration endpoint, and in the **same
   transaction**:
    - moves the previous analysis to history,
    - updates `document_analyses` with the new result,
    - marks the document `completed`,
    - marks the job `completed` and calculates `duration_ms`.

### 7.5 Warn about a decrease in findings

1. The backend compares the number of detected template fields in the new analysis with
   the previous one.
2. If the new one has **fewer** fields than the previous one, the response states this
   explicitly: “reanalysis detected 2 fewer mandatory fields than the previous analysis”.
3. This is **informational**. The new result is saved anyway, as is the previous one.

### 7.6 Compare risk by risk

The count in 7.5 says **how much** changed, not **what**. Since each risk has a `key`
that is stable within the analysis (see
[`ANALYSIS-RESULT-CONTRACT.md`](../ANALYSIS-RESULT-CONTRACT.md)), the comparison
can be made **per risk**:

1. Risks from the new analysis are matched with those from the previous one by `key`.
2. They are classified into three groups:
   - **Persisting**: the `key` is in both analyses.
   - **New**: the `key` is only in the new analysis.
   - **Disappeared**: the `key` is only in the previous analysis.
3. The response reports the three groups and, for risks that persist, whether the
   `data` content changed (for example, the severity).

> **Matching by `key` is exact within a document** and **not** across
> different documents: the key is opaque and generated in the pipeline, so it
> has no meaning outside the analysis that produced it. Comparing two different
> documents would require a business identifier, which is a decision for the management phase
> (PP-13, PP-15).

4. If the new and previous analyses were performed with **different templates**, the
   comparison by key is reported **with that warning**: the risks were extracted
   using different criteria, so “disappeared” may mean “not requested by the new
   template” and not “no longer present”.

---

## 8. Sad paths

| # | Scenario | System behavior | Code |
|---|---|---|---|
| SP-01 | The document **is not archived** | 409. Without the file there is no reanalysis. The message says it must be uploaded again | 409 |
| SP-02 | The **template has not changed** since the original analysis | 409. There is nothing to update | 409 |
| SP-03 | The document **is in progress** | 409. A document that is already being analyzed cannot be reanalyzed | 409 |
| SP-04 | The **signed URL expires** between requesting and using it | Storage rejects it. The UI requests a new one and retries | storage error |
| SP-05 | The **model is not downloaded** on the device | The UI detects this before starting (HU-05) and explains it. The job is not opened | UI error |
| SP-06 | The **device does not support WebGPU** | The UI explains this and offers the alternative path. `[PROPOSED]` In v1 there is only browser mode (ADR-19) | UI error |
| SP-07 | The **active template was deleted** | 404. There is no current template to reanalyze against | 404 |
| SP-08 | Reanalysis **fails midway** (the Worker dies) | The job is `error`, the document returns to `error`, and **the previous analysis remains intact**. It can be retried | 200 with `status = error` |
| SP-09 | The user **does not have `documents.analyze`** | 403 | 403 |
| SP-10 | The document belongs to **another user** | 404 if it belongs to another organization; 403 if it belongs to the same organization and permission is missing. See ADR-30 | 404 / 403 |
| SP-11 | The **reanalysis limit is exceeded** | 429. The limit will be documented when it exists | 429 |
| SP-12 | The **new result does not pass validation** | 422 and nothing is persisted. The previous analysis remains current | 422 |

---

## 9. Edge cases and “stupid” cases

### Edge cases

| # | Case | System behavior |
|---|---|---|
| EC-01 | The **same document is reanalyzed twice** | Each attempt leaves a history entry. The current analysis is the latest. History retains both |
| EC-02 | The template **changed and then reverted** to the previous version | Reanalysis is still offered: the current version is used. History shows the path taken |
| EC-03 | The document has **250 pages** | ~84 chunks. Reanalysis takes as long as the first run, or longer if the new template requests more fields |
| EC-04 | The new template requests **more fields** than the old one | The new result has more information. The comparison does not warn: it only warns when the number **decreases** |
| EC-05 | The **model changed** between the original analysis and reanalysis | History stores the model for each analysis. The difference in results may come from the template, the model, or both |
| EC-06 | Reanalysis takes **longer than the original** | This is normal: the new template may request more fields per chunk. The one-hour total timeout applies as well |
| EC-07 | The **file hash** remains the same | It is used to verify integrity, not to identify the analysis. Reanalysis is not a new document |

### “Stupid” cases

| # | Case | System behavior |
|---|---|---|
| CE-01 | The customer requests reanalysis **with an inactive template** | 422. Only the current template can be used |
| CE-02 | The customer reanalyzes a **logically deleted** document | 404. The deleted document cannot be reanalyzed |
| CE-03 | The customer requests reanalysis **in a loop**, 500 times | The reanalysis limit stops it. `[PENDING]` Define the limit |
| CE-04 | The archived document **is no longer in the bucket** (deleted externally) | Reanalysis fails during download and the job is `error`. The previous analysis **remains available** |
| CE-05 | The current template has a **schema with fields the model cannot fill** | Backend validation rejects it (422). The active template is the responsibility of whoever edits it |
| CE-06 | The customer requests reanalysis of a document **in another scope** | 404. The scope check is the same as HU-09 |

---

## 10. Acceptance criteria

### AC-01: Reanalysis does not ask the user for the file
**Given** an archived document
**When** the user requests reanalysis
**Then** the frontend obtains the PDF from the private bucket through a signed URL
**And** the PDF **never** passes through the backend function
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `frontend/src/views/DocumentAnalysisView.spec.ts` verifies reanalysis does not request a local file and obtains the PDF through `GET /api/v1/documents/{document_id}/download`; the PDF bytes are downloaded directly from private storage.

### AC-02: The previous analysis is retained
**Given** a document with a previous analysis
**When** reanalysis completes
**Then** the previous analysis remains queryable
**And** it was not overwritten
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/integration/test_reanalysis.py::test_registering_result_moves_previous_analysis_to_history` verifies the prior analysis remains in `analysis_history` and points to the new current result.

### AC-03: Reanalysis is another job
**Given** reanalysis in progress
**When** the job is queried
**Then** it has `type = 'reanalysis'`, its own progress, and its own log
**And** the previous job was not modified
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/integration/test_reanalysis.py::test_reanalysis_opens_a_reanalysis_job` verifies a separate `reanalysis` job is created and the document changes to `in_progress`.

### AC-04: It is offered only if the template changed
**Given** a document whose analysis used the current template version
**When** the detail view is opened
**Then** the reanalysis action is not offered
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/unit/test_reanalysis.py::TestReanalysisStatus::test_status_with_same_template_reports_no_change` and `frontend/src/views/DocumentDetailsView.spec.ts` verify the action is unavailable when the active template has not changed.

### AC-05: The template version is recorded
**Given** reanalysis with template version 2
**When** the analysis is queried
**Then** the response contains `template_version = 2`
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/integration/test_reanalysis.py::test_reanalysis_opens_a_reanalysis_job` verifies the requested job uses template version 2; `::test_reanalysis_status_reports_whether_it_is_allowed` returns active version 2.

### AC-06: A failure does not leave the document without an analysis
**Given** reanalysis that fails midway
**When** the job ends in `error`
**Then** the previous analysis remains current and queryable
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/integration/test_reanalysis.py::test_failed_reanalysis_keeps_previous_analysis_current` verifies a mid-run failure preserves the previous current analysis and permits retry.

### AC-07: A decrease in findings is reported
**Given** a previous analysis with 5 detected fields
**When** reanalysis detects 3
**Then** the response says fewer fields were detected than in the previous analysis
**And** the new result is saved anyway
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/unit/test_analysis_comparison.py::TestDetectedFields::test_lost_fields_are_the_difference` verifies the lost-field count; `backend/tests/unit/test_documents.py::TestComparisonInResponse::test_response_includes_comparison_with_previous_analysis` verifies the response warning and that the new result is persisted.

### AC-12: Comparison is by risk, not just a count
**Given** a reanalyzed document with risks `r-a`, `r-b`, and `r-c`
**And** the previous analysis had `r-a`, `r-b`, and `r-d`
**When** the comparison is requested
**Then** the response says `r-a` and `r-b` **persist**, `r-c` is **new**, and
`r-d` **disappeared**
**And** if the templates differ, the response warns about it
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/integration/test_reanalysis.py::test_comparison_reports_all_three_groups` verifies persisting, new, and disappeared risks and the different-template warning.

### AC-13: The key is not used across different documents
**Given** two documents analyzed with the same model and the same template
**When** their risks are compared
**Then** they are **not** matched by `key`, because the key is opaque and only has
meaning within the analysis that produced it
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/unit/test_analysis_comparison.py::TestKeysAcrossDocuments::test_analyses_from_different_documents_are_not_compared` verifies cross-document comparison is rejected with 422.

### AC-08: A document that is not archived cannot be reanalyzed
**Given** a document with no file in storage
**When** reanalysis is requested
**Then** the response is 409 and explains that the file must be uploaded again
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/integration/test_reanalysis.py::test_unarchived_document_cannot_be_reanalyzed` verifies 409 and no job is created.

### AC-09: Permission is checked in the use case
**Given** a user without `documents.analyze`
**When** reanalysis is requested through the API
**Then** the operation is denied even if the router allowed it
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/unit/test_reanalysis.py::TestPermissionAndOwnership::test_nothing_is_queried_without_permission` verifies `documents.analyze` is required before any lookup.

### AC-10: Reanalysis uses the current template
**Given** an active template at version 2
**When** a document is reanalyzed
**Then** the pipeline uses the schema and instruction from version 2
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/integration/test_reanalysis.py::test_reanalysis_opens_a_reanalysis_job` verifies the opened job uses the active version; `frontend/src/views/DocumentAnalysisView.spec.ts` verifies the analysis flow fetches the active template.

### AC-11: Reanalysis persistence is atomic
**Given** completed reanalysis
**When** it is persisted
**Then** the previous analysis moves to history, the new one becomes current, and the document
becomes `completed`, **in a single transaction**
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/integration/test_reanalysis.py::test_registering_result_moves_previous_analysis_to_history` verifies the previous result is archived and the new result becomes current in the persistence transaction.

### AC-14: Reanalysis does not create a new document
**Given** an archived document
**When** it is reanalyzed
**Then** it remains **the same** `document_id` with one current analysis
**And** the archived file is downloaded from storage rather than uploaded again
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `backend/tests/integration/test_reanalysis.py::test_registering_result_moves_previous_analysis_to_history` verifies the same document retains one current analysis while the prior result moves to history; `frontend/src/views/DocumentAnalysisView.spec.ts` verifies the PDF is fetched through the signed storage URL.

> The criterion was numbered AC-12, the same as the risk comparison criterion. The
> duplication is corrected here: the risk comparison retains AC-12 and this one becomes AC-14.

## 11. Focused verification (2026-12-02)

- Backend: `tests/unit/test_reanalysis.py` and `tests/unit/test_analysis_comparison.py` — **31 passed**; `tests/integration/test_reanalysis.py` — **10 passed** against local Supabase. Database not reset.
- Frontend: `reanalysis.spec.ts`, `DocumentDetailsView.spec.ts`, and `DocumentAnalysisView.spec.ts` — **46 passed**.
- API contract: `tests/contract/test_openapi.py` — **7 passed**.
- Manual browser verification is still outstanding; keep HU-10 open until it is completed.
