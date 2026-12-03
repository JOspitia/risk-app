# HU-08 — Work Tracking

## Header

- **HU ID:** `HU-08`
- **Date:** 2026-11-27
- **Status:** Implemented and audited on 2026-12-02. All 14 acceptance criteria are verified against the current implementation and focused test suites.
- **Covers:** RF-17 (report progress: percentage, current step, and elapsed time), RF-18 (record the list of activities performed during analysis), RF-21 (recover an interrupted analysis without manual intervention), RF-12 (report processing status: in progress, completed, or error)
- **Related ADRs:** ADR-14 (tracking in the `jobs` table, with heartbeat), ADR-10 (the queue lives on the client, the state lives on the server)
- **Blocks:** HU-09 (viewing results), HU-10 (reanalyzing)
- **Blocked by:** HU-06 (document registered), HU-07 (analysis reports progress)

---

## 1. Title and description

**Title:** HU-08 — Work Tracking

**Description:** Know **how much is left, how long it has been running, and what has happened** while the document is being analyzed, without reloading the page, blocking the application, or requiring manual intervention if something goes wrong.

Analyzing a 100-page document takes minutes. To the user, a blank screen for four minutes looks like a hang, and they are likely to close the tab. This HU addresses both problems:

1. **Visibility.** A live panel with progress, the current step, elapsed time, and the log of completed steps.
2. **Recovery.** If the user closes the tab or the computer shuts down, the work is detected as abandoned and the document becomes available for retry, without anyone needing to contact support.

The state lives on the server (`jobs` and `job_activities`); execution lives in the browser. The browser **reports**; the server **decides**.

---

## 2. Scope and out of scope

### In scope

| # | Capability |
|---|---|
| 1 | Open a work item and record its initial state (`queued`) |
| 2 | Report progress: percentage, current step, and progress by chunk |
| 3 | Record the activity log (extraction, chunk, reduce, persistence) |
| 4 | Calculate duration on the server, not on the client |
| 5 | Close the work item as `completed`, `error`, or `canceled` |
| 6 | Detect work abandoned due to a missing heartbeat and mark it `interrupted` |
| 7 | Show the live progress panel with polling |
| 8 | Allow an interrupted work item to be retried |
| 9 | Queue multiple documents and process them one at a time |

### Out of scope

| # | Out of scope | Goes in |
|---|---|---|
| 1 | Server-side queue (`pgmq`) | Out of v1 (ADR-10). Documented for hosted mode |
| 2 | Pausing and resuming an analysis midway | Out of scope. The Web Worker cannot be resumed |
| 3 | Running ETL on the server | Out of v1 (ADR-19) |
| 4 | Email progress notifications | Out of scope. Email is already used for user registration |
| 5 | The organization's audit log | Audit gate (`audit_log.view`), not this HU |
| 6 | The results content | HU-09 |

---

## 3. Blockers and dependencies

### What BLOCKS this HU

- **HU-06** (the document is registered and the work item has a `document_id`)
- **HU-07** (the pipeline can report progress by chunk)

### This HU BLOCKS

- **HU-09**: viewing results displays the work item's status and activity log.
- **HU-10**: reanalysis starts from an interrupted work item.

---

## 4. Variables and configuration

| Parameter | Default | Note |
|---|---|---|
| `polling_interval_ms` | 2000 | Polling frequency for the work-item endpoint |
| `heartbeat_timeout_ms` | 120000 | **2 minutes.** Without a heartbeat within this window, the work item is considered abandoned |
| `max_heartbeat_interval_ms` | 30000 | Each progress report carries its own heartbeat |
| `progress_per_chunk` | derived | `100 / total_chunks`, distributed across stages. See below |
| `max_resume_attempts` | 3 | Attempts to resume an interrupted work item from the UI |
| `job_page_size` | 20 | Work-item list page size |

### Progress allocation

Progress is **not projected from elapsed time**. With 50 chunks, each chunk is worth 2 points. If one chunk takes twice as long as the others, projecting by time is misleading: the bar would reach 90% when the work is barely halfway done.

There is **one formula**, and the stages have weights:

```
progress = floor(
    5                                          # text extraction
  + completed_chunks * 85 / total_chunks       # map
  + 8 * completed_reduce_stages / reduce_stages # reduce
  + 2                                          # persistence
)
```

Progress is **monotonic**: it never decreases. A report with a lower percentage than the current one is ignored (or rejected with 409).

The stages have weights because the steps do not take the same amount of time: extracting the text is fast, reducing 50 summaries takes the longest, and persistence is instantaneous. Dividing 100% among chunks alone would leave the bar at 5% for nearly the entire work item.

**One chunk is worth 85/50 = 1.7 points.** With 100 pages, size 3, and overlap 1, the document has 50 chunks, not 34: see `ARCHITECTURE.md` section 6.4.

---

## 5. Assumptions

1. The client reports progress to the reporting endpoint. It **never** writes directly to the database: the database does not accept progress from a client that is not the owner of the work item.
2. Progress is **monotonic**: it never decreases. A report with a lower percentage than the current one is ignored (or rejected with 409).
3. `duration_ms` is calculated on the server from `started_at` and `finished_at`. The client clock is not reliable for this.
4. `current_step` is **human-readable text** ("analyzing chunk 7 of 34"), not a machine state. The UI displays it as-is.
5. The **activity log is additive**. Multiple rows can be recorded per report; the backend only inserts, it does not replace.
6. The **heartbeat travels in the progress report**. It is not a separate endpoint, so it cannot be forgotten.
7. Abandoned work items are marked by the **server, on read**: when someone queries a work item, a document, or the work-item list, any item that has not reported a heartbeat for more than 2 minutes is marked `interrupted` in that same operation. There is no `cron`: on Vercel Hobby, cron jobs run once a day, and an expression every 2 minutes causes deployment to fail (ADR-24).
8. An `interrupted` work item is **not deleted**: its activity log is retained as evidence of how far the analysis got.
9. A document in `in_progress` whose work item is `interrupted` becomes **available for retry**. The retry creates a new work item; the previous one is retained.
10. Polling is sufficient for this volume. If real-time updates are needed later, the same endpoint can serve SSE without changing the contract.
11. The client queue processes **one document at a time**, in the order they were added.

---

## 6. Data model

```
jobs
  id              uuid primary key
  document_id    uuid -> documents(id)
  user_id      uuid -> auth.users(id)
  type            text     -- analysis | reanalysis
  status          text     -- queued | in_progress | completed | error | canceled | interrupted
  progress        int      -- 0 to 100, monotonic
  current_step     text     -- 'analyzing chunk 7 of 34'
  mode            text     -- browser_local | python_server
  started_at     timestamptz
  finished_at   timestamptz
  duration_ms     bigint   -- calculated on the server
  error_message   text
  created_at      timestamptz
```

```
job_activities
  id            uuid primary key
  job_id    uuid -> jobs(id)
  type          text   -- extraction | chunk | reduce | persistence
  message       text
  start_page int
  end_page    int
  duration_ms   int
  created_at    timestamptz
```

**`job_activities` has no `user_id`.** It belongs to the work item, which already has an owner. Adding it would duplicate the source of truth for isolation.

**`status = 'interrupted'` is added to the list of states.** It is the state assigned to abandoned work when lazy expiration detects it. It is not a successful terminal state: the document still has no result.

**`jobs.last_heartbeat_at` is required.** Without it, there is no way to know when the last report arrived: `created_at` is not suitable because later reports do not update it. The partial index `jobs (status, last_heartbeat_at)` supports the expiration query.

---

## 7. Main happy path

### 7.1 Open the work item

1. The user selects a PDF (HU-06 has already registered it).
2. The frontend calls `POST /api/v1/jobs` with the `document_id` when starting the analysis, not during upload/archive (PP-22, ADR-47).
3. The backend:
   - checks the `documents.analyze` permission **in the use case**,
   - checks that a work item is not already open for that document,
   - creates the work item in `queued`, `progress = 0`,
   - responds with 201 and `job_id`, `status`, and `progress`.
4. The frontend adds the work item to the client queue.

### 7.2 Report progress

1. The Web Worker finishes extraction and calls the reporting endpoint with `progress = 5`, `current_step = "extracting text"`, and the `extraction` activity.
2. For each completed chunk, the client reports:
   - `progress` calculated from the fraction of completed chunks,
   - `current_step = "analyzing chunk 7 of 34"`,
   - the `chunk` activity with `start_page`, `end_page`, and `duration_ms`.
3. Each report carries its **heartbeat**: the `heartbeat` field with the client's time.
4. The backend:
   - checks that the work item exists and that the client is its owner,
   - **ignores** a report with progress lower than the current value (it is not an error, just network noise),
   - **rejects with 409** a report for a work item that is already closed,
    - updates `progress`, `current_step`, and `heartbeat`,
   - inserts the `job_activities` rows.
5. The UI, which polls every 2 seconds, reflects the new state.

### 7.3 Close the work item

1. When reduce finishes, the client sends the results (HU-07) and the backend, in the same transaction, marks the work item `completed`, calculates `duration_ms`, and records the `persistence` activity.
2. The frontend stops polling that work item and displays the summary.

### 7.4 Recover an interrupted work item

1. The user closes the tab halfway through the analysis. The work item remains in `in_progress`.
2. Two minutes pass without a heartbeat.
3. When the user reopens the application and queries their documents, the backend detects the work item without a heartbeat, marks it `interrupted`, releases the document, and writes an activity with the reason. **This is the same request**: no background task runs beforehand.
4. The user sees the document with the "interrupted" status and the option to **retry**.
5. On retry, a **new work item** (`analysis`) is created for the same document. The previous work item is retained as history.

---

## 8. Unhappy paths

| # | Scenario | System behavior | Code |
|---|---|---|---|
| SP-01 | The client reports progress for someone else's work item | 403. Ownership is checked in the use case, not only in the policy | 403 |
| SP-02 | The client reports progress for an **already closed** work item | 409. Progress for a completed work item is not accepted | 409 |
| SP-03 | A report contains **lower progress** than the current value | It is ignored and the current state is returned. This is network noise, not a failure | 200 |
| SP-04 | The work item **does not exist** | 404 | 404 |
| SP-05 | The client **does not have permission** to analyze | 403 | 403 |
| SP-06 | An **open** work item already exists for the same document | 409. A document cannot be analyzed twice at once | 409 |
| SP-07 | The client **loses its connection** midway through analysis | Local analysis continues. Reports fail, are retried when the connection returns, and the work item becomes `interrupted` if it is not recovered within the timeout | 503 on reporting |
| SP-08 | The **tab is closed** midway through analysis | The work item remains `in_progress` without a heartbeat. Lazy expiration marks it `interrupted` on the next read | HU-08 (mechanism) |
| SP-09 | The browser **runs out of memory** or the Worker dies | An `error` is reported with the reason. The document is in `error` and can be retried | 200 with `status = error` |
| SP-10 | **No one queries** the abandoned work item | The work item remains `in_progress` until someone checks it. This is harmless: the document is only released when the user returns | deferred behavior |
| SP-11 | The client reports a **huge activity log** (thousands of rows) | 422 due to the per-report activity limit. The backend does not accept arbitrary amounts | 422 |
| SP-12 | The **report has a future-dated heartbeat** | The heartbeat is ignored for abandoned-work detection (the client clock is unreliable), but the rest of the report is accepted | 200 |

---

## 9. Edge cases and "stupid" cases

### Edge cases

| # | Case | System behavior |
|---|---|---|
| EC-01 | A **1-page** document | One chunk. Progress jumps from 5 to 90 and then to 100. It looks odd but is correct |
| EC-02 | The document has **0 chunks** | Error before opening the work item. There is nothing to report |
| EC-03 | The total number of chunks is **1** | `floor(100/1) = 100` points per chunk. The bar jumps forward. Correct |
| EC-04 | The fractions' **fractional parts sum to more than 100** | The calculation is normalized: the actual sum of the fractions is used. There are no hard-coded standalone numbers |
| EC-05 | A work item remains in `in_progress` **without any activity** | Valid: the work item was created but the Worker did not start. Lazy expiration marks it `interrupted` |
| EC-06 | The client reports **many activities at once** | All are inserted in a single transaction. Either all are saved or none are |
| EC-07 | The work item is **retried three times** | Automatic retry is no longer offered on the fourth attempt. A retry loop on a problematic document is a client failure, not a system failure |
| EC-08 | Two tabs of the **same user** use the same document | The second receives 409 when opening the work item. The document is not processed twice |
| EC-09 | Analysis finishes **in less than one second** | `duration_ms` may be 0. It is displayed as "less than one second" |

### "Stupid" cases

| # | Case | System behavior |
|---|---|---|
| CE-01 | The client reports progress **without having done anything** | Accepted. The backend cannot know whether the Worker is making progress; it only knows that the work-item owner is reporting |
| CE-02 | The client reports `progress = 100` all at once | Accepted. The client declares progress. What the backend guarantees is that a result that has not passed validation is **not** saved |
| CE-03 | The client sends the **document text** inside an activity-log message | 422. The activity log is a short status message. Document text is never written to the log or activity log |
| CE-04 | The client reports with an **invented** `job_id` | 404. Other users' UUIDs cannot be guessed |
| CE-05 | The client tries to **close someone else's work item** | 403 |
| CE-06 | The client **repeats the same report** three times (network retry) | Activities are inserted using the client report ID, so the retry does **not duplicate** rows |
| CE-07 | The client reports a heartbeat with a **very old client time** | The heartbeat is compared against the server clock to decide abandonment, but **duration** is always calculated using the server clock |

---

## 10. Acceptance criteria

### CA-01: Progress never decreases
**Given** a work item with `progress = 40`
**When** the client reports `progress = 20`
**Then** the stored value remains 40
**And** the response returns the current state, not an error
**PASS** — `backend/tests/integration/test_jobs.py::test_report_is_monotonic_and_activity_is_idempotent` verifies lower progress is ignored and the stored value remains unchanged.

### CA-02: Another user's work item cannot be touched
**Given** another user's work item
**When** the client reports progress
**Then** the response is 403
**And** neither the work item nor its activity log is modified
**PASS** — `backend/tests/integration/test_jobs.py::test_another_user_cannot_report_job` verifies 403 and confirms that progress does not change.

### CA-03: A closed work item does not accept progress
**Given** a work item in `completed`
**When** the client reports progress
**Then** the response is 409
**PASS** — `backend/tests/integration/test_jobs.py::test_closed_job_rejects_progress` verifies the API returns 409.

### CA-04: The server calculates duration
**Given** a work item with `started_at` and `finished_at`
**When** the work item is queried
**Then** `duration_ms` is the difference calculated by the server
**And** the client cannot write it
**PASS** — `backend/tests/integration/test_jobs.py::test_server_calculates_duration_and_rejects_client_duration` compares the value against server timestamps and verifies 422 if the client sends `duration_ms`.

### CA-05: Abandonment is detected without intervention
**Given** a work item in `in_progress` with no heartbeat for more than 2 minutes
**When** someone queries the work item or document
**Then** the work item becomes `interrupted`
**And** the document becomes available for retry
**And** the operation does not depend on any background task or `cron`
**PASS** — `backend/tests/integration/test_jobs.py::test_expiration_and_retry_create_new_job` verifies lazy expiration, activity retention, and retry with a new job ID.

### CA-06: Retrying creates a new work item
**Given** an `interrupted` work item
**When** the user retries
**Then** a new work item is created for the same document
**And** the previous work item and its activity log are retained
**PASS** — `backend/tests/integration/test_jobs.py::test_expiration_and_retry_create_new_job` verifies a new ID is created while the prior job and activity remain; `test_retry_limit_is_enforced` verifies the retry limit. `frontend/src/views/JobsView.spec.ts` verifies retry visibility and that it is hidden at the limit.

### CA-07: The activity log is additive
**Given** a work item with 12 activities
**When** the client reports 3 more activities
**Then** the work item has 15
**And** none of the previous 12 are modified
**PASS** — `backend/tests/integration/test_jobs.py::test_report_is_monotonic_and_activity_is_idempotent` sends distinct activities and verifies both are retained.

### CA-08: A network retry does not duplicate the activity log
**Given** a report that has already been received
**When** the client resends it with the same report ID
**Then** the activities are not duplicated
**PASS** — `backend/tests/integration/test_jobs.py::test_report_is_monotonic_and_activity_is_idempotent` resends the same `report_id` and verifies that it is not duplicated.

### CA-09: Progress is calculated by fraction of work completed
**Given** a document with 50 chunks
**When** 17 chunks are completed
**Then** the reported progress includes the fraction of completed chunks
**And** it is not projected based on elapsed time
**PASS** — `frontend/src/views/DocumentAnalysisView.spec.ts` verifies progress from completed chunks (including current chunk and total); the focused suite passed.

### CA-10: The panel updates automatically
**Given** a work item in progress
**When** the user views the screen
**Then** progress, the current step, and the activity log update without reloading the page
**And** the application remains responsive during analysis
**PASS** — `frontend/src/views/JobsView.spec.ts` verifies automatic refresh of the selected job every two seconds, including progress and activity, without reloading.

### CA-11: Document text does not reach the activity log
**Given** an analysis with a `chunk` activity
**When** the activity log is read
**Then** it contains status, pages, and duration
**And** no fragment of the document text
**PASS** — `backend/tests/integration/test_jobs.py::test_activity_rejects_document_text` rejects document text in activity messages.

### CA-12: Permission is checked in the use case
**Given** a user without `documents.analyze`
**When** they open a work item through the API endpoint
**Then** the operation is denied even if the router allowed it
**PASS** — `backend/tests/unit/test_jobs.py::test_open_job_requires_permission_before_persisting` verifies the use case denies access before repository persistence.

### CA-13: Multiple documents are processed in order
**Given** five queued documents
**When** the client processes the queue
**Then** they are processed one at a time, in the order they were added
**And** each has its own work item with its own progress
**PASS** — `frontend/src/services/analysisQueue.spec.ts` verifies order, deduplication, and advancement; `frontend/src/views/DocumentAnalysisView.spec.ts` verifies sequential processing and a separate job for each document.

### CA-14: Analysis does not block the interface
**Given** a document with 50 chunks
**When** it is analyzed
**Then** the interface remains responsive throughout the analysis
**And** the heavy work runs in the Web Worker
**PASS** — `frontend/src/views/DocumentAnalysisView.spec.ts` verifies that analysis runs through the worker-backed engine and the screen remains interactive during inference.

### Focused verification (2026-12-02)

- Backend: `tests/unit/test_jobs.py` and `tests/integration/test_jobs.py` — **14 passed** against local Supabase, including the retry-limit and closed-job RPC error mappings. The local database was not reset.
- Frontend: `JobsView.spec.ts`, `analysisQueue.spec.ts`, and `DocumentAnalysisView.spec.ts` — **22 passed**.
- Static checks: Ruff passed for the job adapter and related tests.
