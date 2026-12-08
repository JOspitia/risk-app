# HU-09 — Results viewing and download

## Header

- **HU ID:** `HU-09`
- **Date:** 2026-11-27
- **Status:** Implemented and audited on 2026-12-02. CA-01–CA-15 were checked against current routes, implementation, and focused tests. CA-16 was added and verified on 2026-12-03 with the readable results screen (ADR-83).
- **Covers:** RF-09 (list and view documents and results, with pagination and scope filtering), RF-19 (deliver the result as JSON of block summaries plus the executive summary, mapped by DTO), RF-23 (download the document through a temporary link, only for users with permission), RF-10 (apply the agreed visibility policies)
- **Related ADRs:** ADR-15 (the result is JSON of block summaries + executive summary, delivered by DTO), ADR-17 (visibility is determined by permission), ADR-20 (the file is in private storage), ADR-83 (the analysis states the template name and the analysis timestamp)
- **Blocks:** HU-10 (reanalysis)
- **Blocked by:** HU-01 (session), HU-02 (permissions), HU-07 (the result exists)

**Browser acceptance (ADR-99):** A signed-in user with `documents.view` can open
`/documents` and `/documents/:id`. Without it, both URLs redirect to Home before
rendering the document view. The API still responds as specified in SP-03.

---

## 1. Title and description

**Title:** HU-09 — Results viewing and download

**Description:** Return to an analyzed document and **see what came out**: the executive summary,
the extracted risk fields, the block-by-block details with the page each piece of data came from,
and the log of how it was processed.

And, if the document was archived, **download it** to revisit it.

Three things address visibility, the stated objective of the permissions system:

1. **List** visible documents with pagination and scope filtering.
2. **View** the complete details and analysis in a stable format, defined by a
   DTO, not by the shape of the table.
3. **Download** the original file through a temporary expiring link, and only if
   permission authorizes it.

---

## 2. Scope and out of scope

### In scope

| # | Capability |
|---|---|
| 1 | List documents with pagination and page metadata |
| 2 | Filter the list by status, scope, and document |
| 3 | View a document's details: status, pages, error, associated job |
| 4 | View the complete analysis mapped by DTO |
| 5 | View block-by-block details, with their structured data and page |
| 6 | Download the original file through a 1-hour signed URL |
| 7 | Hide documents the user cannot view, without listing them |
| 8 | Indicate that a document is in progress and how far along it is |
| 9 | Preview the archived PDF in the browser without forcing its download |

### Out of scope

| # | Out of scope | Goes in |
|---|---|---|
| 1 | Export to Excel or CSV | Outside v1. The DTO is already the extension point |
| 2 | Search within document text | Out of scope. The JSON stores what is needed |
| 3 | Conversational chat about results | Out of scope (DP-07) |
| 4 | Delete documents and their files | RF-25, deletion gate |
| 5 | Compare two analyses of the same document | Outside v1. HU-10 lays the groundwork for having more than one |
| 6 | Share a document with another user | The `documents.share` permission exists; the sharing screen is not part of this HU |
| 7 | Reanalyze | HU-10 |

---

## 3. Blockers and dependencies

### What BLOCKS this HU

- **HU-01** (session: no query without a JWT)
- **HU-02** (permissions: no visibility without permission)
- **HU-07** (the result exists and is validated)

### This HU BLOCKS

- **HU-10**: reanalysis starts from an archived document viewed here.

---

## 4. Variables and configuration

| Parameter | Default | Note |
|---|---|---|
| `page` | 1 | Clamped, not rejected |
| `size` | 20 | Maximum 100 |
| `signed_url_duration` | 3600 s | **1 hour.** `[PROPOSED]` Confirm with the customer |
| `status` | all | Lifecycle filter; the wire enum is part of the coordinated ADR-74 contract migration |
| `scope` | organization scope | Current-user or organization scope; the wire enum is part of the coordinated ADR-74 contract migration |
| `template_id` | no filter | UUID of the version selected by name and version number; includes current and historical analyses (ADR-55) |
| `max_chunks_per_query` | 100 | Chunk detail page size |

### Scope filter

Scope is **what the permission allows**, not a fixed rule:

| Scope | What it includes |
|---|---|
| Current-user scope | Documents whose `user_id` is the current user |
| Organization-wide scope | All documents in the user's organization. **Requires** `analyses.view_all` |

An `analyst` who requests organization-wide scope **without** `analyses.view_all` receives their own list,
not a 403: missing permission results in fewer results, not an error.
Missing permission is denied **for the action**, not for reading one's own documents.

---

## 5. Assumptions

1. **The database JSON is not returned raw.** The DTO determines what is exposed. Adding a column to
   the table does not add a field to the response.
2. The DTO **contains no business logic or data access**. It only maps.
3. The list returns **pagination metadata** (`total`, `totalPages`, `hasNext`,
   `hasPrevious`). A bare array is not enough to render the controls.
4. **Documents the user cannot view do not appear.** They are not returned with
   empty fields or a marker: they do not appear. An invisible document must not be
   guessable by its identifier.
5. **Block details** are paginated like the list. A 250-page document
   has ~84 blocks.
6. **Download uses a signed URL**, not the backend. The PDF does not pass through the
   Vercel function: the request body is limited to 4.5 MB and the file system is read-only.
7. The **signed URL expires in 1 hour**. After that, the link stops working and a new one must be
   requested.
8. The **SHA-256 hash is used for deduplication**, not exposed in public responses. It is
   an internal identifier.
9. The **status of a document in progress** is read from the job: progress, current step, and
   duration. If the job is `interrupted`, the document is shown as such, not as
   "in progress" forever.
10. The list is ordered by `created_at desc`. This is the order the user expects.
11. **The auditor has read-only access.** Their write endpoints respond 403.
12. An account without an organization has no effective permissions (HU-02, SP-02); document queries respond 403 until it is associated with an organization.

---

## 6. Data model

This HU **does not create tables**. It queries existing ones:

```
documents        -> list and details
chunks           -> block-by-block details
document_analyses -> complete analysis (output DTO)
jobs             -> status and progress of the document in progress
```

### The output DTO

```python
class ChunkSummaryResource(BaseModel):
    chunk_index: int
    pages: str
    summary: str

class AnalysisResource(BaseModel):
    """What the client sees of the analysis. The security boundary."""
    document_id: UUID
    total_chunks: int
    executive_summary: str | None
    risks: list[dict]
    summaries: list[BlockSummaryResource]
    template_version: int | None
    template_name: str | None
    analyzed_at: datetime | None
```

**Not returned:** `user_id`, `sha256_hash`, `file_path`, internal `organization_id`, or
any column not in the DTO. `file_path` is the **most sensitive**: it is the path in
the private bucket, and although it is useless by itself, it does not need to be sent.

---

## 7. Main happy path

### 7.1 List documents

1. The user opens the document list.
2. The frontend calls `GET /api/v1/documents?page=1&size=20&scope=organization`.
3. The backend:
   - resolves the audit context (user, role, organization),
   - checks the `documents.view` permission **in the use case**,
   - builds the query with the scope filter derived from the permission,
   - counts the total and paginates,
   - responds with the pagination envelope.
4. The UI renders the controls: current page, total, next, previous.

### 7.2 Filter

1. The user chooses a status, scope, or template.
2. The frontend repeats the request with the filter. The query is **clamped**, not rejected:
   a `size = 500` becomes 100.
3. The list updates. The filter lives in the URL, so the user can share
   the link to their view.

### 7.3 View details

1. The user opens a document.
2. The frontend calls `GET /api/v1/documents/{document_id}`.
3. The backend checks **the permission first** and **then the row** (ADR-30):
   - if the permission required by the action is missing, it responds **403**,
   - if the permission exists but the row does not appear (it does not exist, or it belongs to another organization and RLS
     filtered it out), it responds **404**.
4. The response includes name, pages, status, dates, any error, and the job status if it is
   still in progress.
5. If the document is in progress, the frontend queries the job and displays progress.

### 7.4 View the analysis

1. The frontend calls `GET /api/v1/documents/{document_id}/analysis`.
2. The backend builds `AnalysisResource` from the model: executive summary, risks,
   block summaries, template version, template name, and the analysis timestamp (ADR-83).
3. The UI states **what was analysed** before the findings: the template name and the
   version used, the date of the analysis, the number of findings, and the number of
   sections reviewed. The name is absent when the template is not visible to the reader,
   and the version is stated even when that version is no longer active (EC-06).
4. The UI displays the executive summary and the findings as readable blocks: title,
   description, the extracted fields with their labels, the pages where the finding was
   found, the quote from the document, and the confidence as a readable label.

### 7.5 View block-by-block details

1. The frontend calls `GET /api/v1/documents/{document_id}/chunks?page=1&size=20`.
2. The response includes, for each block: index, page range, summary, and structured data.
3. The UI lets the user see **which page each piece of data came from**.

### 7.6 Download the file

1. The user clicks "Download original".
2. The frontend calls `GET /api/v1/documents/{id}/download`.
3. The backend:
   - checks the `files.download` permission **in the use case**,
   - checks that the document has a file path,
   - generates a **signed URL** valid for 1 hour against the private bucket,
   - responds 200 with the URL and expiration date.
4. The browser opens the URL. The file downloads directly from private storage.

### 7.7 Preview the file

1. The user clicks "Preview".
2. The frontend requests the same signed link, subject to the same download permission.
3. It opens the URL without the `download` parameter, so the browser displays the PDF inline if it has a built-in viewer.
4. Preview does not remove or replace "Download original".

---

## 8. Sad paths

| # | Scenario | System behavior | Code |
|---|---|---|---|
| SP-01 | The document **does not exist** | 404 | 404 |
| SP-02 | The document belongs to **another organization** | 404. RLS filters the row and the response does not confirm that the identifier exists | 404 |
| SP-02b | The document belongs to the **same organization** but the action permission is missing | 403. The user already knows it exists: it is in their team. Hiding it adds no security | 403 |
| SP-03 | The user **does not have `documents.view`** | 403. Missing permission is denied | 403 |
| SP-04 | They request organization-wide scope **without `analyses.view_all`** | 200 with their own list. Fewer results, not an error | 200 |
| SP-05 | `size = 500` | Clamped to 100. Not an error | 200 |
| SP-06 | `page = 0` or `page = -1` | Clamped to 1. Not an error | 200 |
| SP-07 | `size = 0` | Clamped to the minimum (1). Not an error | 200 |
| SP-08 | **Download** is requested without `files.download` | 403 | 403 |
| SP-09 | The document **has no archived file** | 409. The document was analyzed but the file was not saved. This is explained in the message | 409 |
| SP-10 | The **signed URL has expired** | Storage responds 400 or 403. The UI detects the expiration and requests a new one | storage error |
| SP-11 | The **analysis does not exist yet** (document in progress) | 404 from the analysis endpoint, and the details show progress. No empty analysis is returned | 404 |
| SP-12 | The **document is in error** | The details include `error_message`. The analysis endpoint responds 404: there is no analysis | 404 |
| SP-13 | The user requests **pages beyond the total** | 200 with empty `data` and correct metadata. `hasNext = false` | 200 |
| SP-14 | The **JWT expired or was revoked** | The context is anonymous and the request is rejected with 401 | 401 |

---

## 9. Edge cases and "stupid" cases

### Edge cases

| # | Case | System behavior |
|---|---|---|
| EC-01 | The user **does not belong to any organization** | They have no effective permissions (HU-02, SP-02); document queries respond 403 until they are associated with an organization |
| EC-02 | The document is **completed but has no executive summary** (the template does not require one) | `executive_summary = null` is returned. The UI displays "no summary". Not an error |
| EC-03 | The analysis has **0 blocks** | `total_chunks = 0` and the summary list is empty. The UI says so |
| EC-04 | The document has **only 1 block** | Returned just like one with 50. Block detail pagination does not show useless controls |
| EC-05 | The **list total is 0** | `total = 0`, `totalPages = 0`, `hasNext = false`. The UI displays the empty state |
| EC-06 | The **template was deactivated** after analysis | The analysis retains its `template_version`. The version used is shown, not the active template |
| EC-07 | The user requests **organization-wide scope** and the organization has 500 documents | Normal pagination. The total is the organization's total |
| EC-08 | A **logically deleted** document (`deleted_at`) | It does not appear in the list and cannot be opened. The signed file URL stops working |

### "Stupid" cases

| # | Case | System behavior |
|---|---|---|
| CE-01 | The user requests details for a document with an **invented ID** | 404. UUIDs are not guessable |
| CE-02 | The user tries to view **another user's analysis** in the same organization | 403 without `analyses.view_all`; 200 with it. Permission decides, and permission is checked before querying |
| CE-03 | The client requests **1000 blocks** in a single call | Clamped to 100 and pagination metadata is returned |
| CE-04 | The user requests **download 50 times in a row** | Each request returns a new URL valid for 1 hour. There is no limit in v1; this is documented as possible abuse |
| CE-05 | The document has a **name with unusual characters** (quotes, line breaks) | Escaped during serialization. The UI displays it literally, without interpreting HTML |
| CE-06 | The client requests the analysis with **another `document_id`** and the `id` of one of its own analyses | 404. The analysis is looked up by `document_id`; a standalone ID is not accepted |
| CE-07 | The client requests the list **without the authorization header** | 401 |
| CE-08 | The **bucket path** is leaked in the list | Does not happen: `file_path` is not in any list or detail DTO. If it appears, it is a bug |

---

## 10. Acceptance criteria

### CA-01: Raw JSON is not returned
**Given** a persisted analysis with `user_id` and `sha256_hash`
**When** the analysis endpoint is queried
**Then** the response does not contain `user_id`, `sha256_hash`, or `file_path`
**PASS** — `backend/tests/integration/test_document_queries.py::test_analysis_is_retrieved_without_exposing_bucket_path` verifies the analysis DTO excludes `user_id` and `file_path` while returning the documented result fields.

### CA-02: The response distinguishes permission from isolation
**Given** a document belonging to **another organization**
**When** its details are requested
**Then** the response is 404
**And** the body does not confirm that the document exists
**Given** a document in the **same organization** for which permission is missing
**When** its details are requested
**Then** the response is 403
**PASS** — `backend/tests/integration/test_document_queries.py::test_document_from_another_organization_returns_404` and `::test_details_are_denied_before_lookup_without_document_view_permission` verify 404 isolation and 403 permission denial.

### CA-03: Pagination includes metadata
**Given** 47 visible documents
**When** page 1 is requested with a size of 20
**Then** the response includes `data`, `page`, `size`, `total`, `totalPages`, `hasNext`, and
`hasPrevious`
**PASS** — `backend/tests/integration/test_document_queries.py::test_listing_returns_documents_and_page_metadata` verifies the response envelope and all pagination metadata.

### CA-04: Out-of-range parameters are clamped
**Given** a request with `size = 500` and `page = 0`
**When** it is processed
**Then** the response is 200 with `size = 100` and `page = 1`
**PASS** — `backend/tests/integration/test_document_queries.py::test_pagination_is_clamped_instead_of_rejected` verifies clamping and an empty out-of-range page.

### CA-05: Permission determines scope
**Given** an `analyst` without `analyses.view_all`
**When** they request organization-wide scope
**Then** the response is 200 with only their own documents
**PASS** — `backend/tests/integration/test_document_queries.py::test_analyst_without_view_all_permission_sees_only_own_documents_with_organization_filter` verifies the request returns only the requester's documents.

### CA-06: Permission is checked in the use case
**Given** a user without `documents.view`
**When** they invoke the list endpoint through the API
**Then** the operation is denied even if the router allowed it
**PASS** — `backend/tests/integration/test_document_queries.py::test_missing_document_view_permission_returns_403` verifies list denial, and `::test_details_are_denied_before_lookup_without_document_view_permission` verifies detail denial.

### CA-07: Download uses a signed URL
**Given** a document with an archived file
**When** download is requested
**Then** the response is a signed URL expiring in 1 hour
**And** the PDF does not pass through the backend function
**PASS** — `backend/tests/integration/test_documents.py::test_document_is_archived_and_downloaded_as_attachment` verifies the signed URL expires in 3600 seconds and the PDF is fetched directly from storage.

### CA-08: Download requires permission
**Given** a user without `files.download`
**When** they request the download
**Then** the response is 403 and no URL is generated
**PASS** — `backend/tests/integration/test_documents.py::test_api_does_not_return_download_without_file_download_permission` verifies 403 and no signed URL.

### CA-09: Block details say which page each piece of data came from
**Given** an analysis of 50 blocks
**When** block-by-block details are queried
**Then** each block includes its index, page range, and structured data
**PASS** — `backend/tests/integration/test_document_queries.py::test_chunks_identify_the_source_page_of_each_value` verifies page ranges and structured chunk details.

### CA-10: A document in progress shows its progress
**Given** a document whose job is on chunk 7 of 34
**When** its details are queried
**Then** the response includes progress and the current step
**PASS** — `backend/tests/integration/test_document_queries.py::test_details_show_job_progress` verifies progress and current step in document details.

### CA-11: A document without analysis does not return an empty analysis
**Given** a document in `in_progress` or `error`
**When** the analysis endpoint is requested
**Then** the response is 404, not an analysis with empty fields
**PASS** — `backend/tests/integration/test_document_queries.py::test_document_without_analysis_returns_404` verifies no empty analysis resource is returned.

### CA-12: The auditor can only read
**Given** a user with the `auditor` role
**When** they attempt a write operation on documents
**Then** the response is 403
**PASS** — `backend/tests/integration/test_documents.py::test_user_without_permission_cannot_register_documents` and `::test_direct_storage_rejects_user_without_analysis_permission` verify an auditor is denied document registration and direct upload.

### CA-13: The filter lives in the URL
**Given** a list filtered by status
**When** the user reloads the page
**Then** the filter is retained and the same list is shown
**PASS** — `frontend/src/views/DocumentsView.spec.ts` verifies status and template filters are written to the URL and the API is queried with those filters.

### CA-14: The bucket path is never exposed
**Given** any list or details
**When** the response is reviewed
**Then** no field contains the object path in storage
**PASS** — `backend/tests/integration/test_document_queries.py::test_listing_does_not_expose_bucket_path` and `::test_analysis_is_retrieved_without_exposing_bucket_path` verify list and analysis responses omit storage paths.

### CA-15: The PDF can be previewed without forcing download
**Given** an archived document and `files.download` permission
**When** the user clicks "Preview"
**Then** the PDF is displayed inline without the `download` parameter
**PASS** — `frontend/src/views/DocumentsView.spec.ts` verifies the signed PDF opens in an in-app preview without the download parameter; `frontend/src/views/DocumentDetailsView.spec.ts` verifies the same behavior from document details.

### CA-16: The reader is told what was analysed, in plain language
**Given** an analysis whose template is visible to the reader
**When** the results screen is opened
**Then** the screen states the template name and version, the date of the analysis, the number of findings, and the number of sections reviewed, before the findings
**And** the findings and the sections are presented as readable lists with labelled fields, without a raw payload dump
**And** the version is still stated when the template name is not visible to the reader
**PASS** — `frontend/src/views/DocumentDetailsView.spec.ts` verifies "states what was analysed before the findings", "shows the version alone when the template name is not visible", and "shows the extracted fields with labels instead of a raw payload dump"; `backend/tests/unit/test_document_queries.py` verifies `template_name` and `analyzed_at` in the resource and a null name when the template is not visible.

## 11. Verification evidence

- Backend: `tests/unit/test_document_queries.py`, `tests/unit/test_documents.py`, `tests/integration/test_document_queries.py`, and `tests/integration/test_documents.py` — **42 passed** (19 unit, 23 integration) against local Supabase; database not reset.
- Frontend: `src/views/DocumentsView.spec.ts` and `src/views/DocumentDetailsView.spec.ts` — **48 passed** (20 and 28).

### 11.1 Verification after the readable results screen (2026-12-03)

- Backend: `uv run pytest -q` — **449 passed, 158 skipped**; `uv run pytest tests/integration -q` against local Supabase — **158 passed**; `ruff check .` clean, `mypy app` clean, `lint-imports` with 4 contracts kept.
- Frontend: `npm run test` — **502 passed in 68 files**; `npm run typecheck` clean; `npm run lint` with 0 errors and 9 warnings; `npm run verify:design` with 154 files reviewed and no violations; `npm run build` succeeded.
- Documentation verifier: 31 files analyzed, no problems.
