# Manual validation guide — the verification gates

> **What this is:** a checklist to validate by hand, in the running application, the
> pull request that closes the pending gates of `CHECKLIST.md`.
>
> **Who it is for:** the person who reviews the change before or after the merge and
> wants to see, with their own eyes, that the behavior is what the pull request claims.
>
> **Written:** 2026-12-07. Branch: `feat/verification-gates-pending` (pull request #72).

---

## 1. What the pull request changed, in one page

Most of the work is **invisible on purpose**: the gates of `CHECKLIST.md` asked for
*proof*, and the proof is tests, verifiers and scripts. A reader of the interface must
see almost nothing change.

| # | Change | Where you see it | Visible? |
|---|---|---|---|
| 1 | The job use cases return a DTO instead of the raw row | The API responses of `/api/v1/jobs` | **No** — the responses are the same |
| 2 | The LLM boundary is pinned by a test | Nothing | No |
| 3 | The extraction of the PDF runs in a Web Worker | The analysis, while it runs | Yes — the interface stays responsive |
| 4 | The WebGPU requirement is stated before the analysis | Every screen, and the analysis screen | Yes, on a device without WebGPU |
| 5 | The missing components of the design system exist (`PanelTitle`, `AnalysisProgress`) | The panel headings and the analysis progress | Yes, visually the same as before |
| 6 | The screens use the components instead of drawing their own | The buttons, fields, tables and cells | Yes, visually the same as before |
| 7 | The pentest form keeps its dates as strings | The report date and the expiration date | Yes, only if you clear a date |
| 8 | Deleting a report deletes its PDF response objects | The `responses` bucket | Yes, in the bucket |
| 9 | The new verifiers and scripts | `npm run build`, `backend/scripts/`, `frontend/scripts/` | Yes, in the commands |
| 10 | `CHECKLIST.md` carries the evidence of every closed gate | The checklist | Yes, in the document |

**The principle to check against:** items 1, 3, 4, 5 and 6 must be **imperceptible** for
the person who uses the product, except for the responsiveness of item 3 and the message
of item 4. Anything else that looks different is a finding.

---

## 2. Before you start

- The local stack: `supabase start` from the repository root (Postgres, Auth, PostgREST
  and Storage).
- The backend: `uv run python -m uvicorn app.main:app --reload` from `backend/`.
- The frontend: `npm run dev` from `frontend/`.
- Seeded data with at least one pentest, one finding and one uploaded report, so the
  screens are not empty.
- A browser with **WebGPU disabled** for check B (Chrome: `chrome://flags` →
  *WebGPU* → Disabled; or the DevTools Sensors panel).
- The test credentials of a user with `documents.view`, and another one with
  `documents.delete` for check F.

---

## 3. The checks

### A. The home did not change (the default layout)

1. Sign in and open `/` (the attention inbox).
2. **Expected:** the heading "Attention", the four indicators — *Open vulnerabilities*,
   *Overdue*, *Pending follow-ups*, *Active acceptances* — and the list of items that
   need a decision. Nothing else: no per-status counters, no charts, no widget
   configuration.
3. The four numbers must match the ones the API returns:
   `GET /api/v1/risks/summary` → `open`, `overdue`, `pending_follow_ups`,
   `current_acceptances`.

> This check protects **ADR-79**. If the home shows anything new, the change went past
> what was decided.

### B. The WebGPU requirement is stated before the analysis

1. Disable WebGPU in the browser and reload.
2. **Expected on every screen except the analysis one:** a notice at the top that says
   the local analysis needs WebGPU and that this device does not provide it.
3. Open `/documents/new` (or the analysis screen of a document).
   **Expected:** the notice appears *in the context of the analysis* instead of the
   global one, and the **Analyze** button is **disabled**.
4. Click the Analyze button anyway (it is disabled, so nothing should happen).
   **Expected:** nothing starts — no job is created, no PDF is requested, no pipeline
   runs. The screen states that the analysis cannot start on this device.
5. Re-enable WebGPU, reload.
   **Expected:** the notice disappears and the Analyze button is enabled again.

### C. The extraction runs in a Web Worker (the interface stays responsive)

1. Start an analysis of a document with many pages (a real 100-page file is the best
   case: generate one with `node scripts/make-large-pdf.mjs --pages 100 --size-mb 30
   --out ../tmp/report.pdf` from `frontend/`).
2. **While it runs:** scroll the page, open the browser's DevTools and watch the
   **Performance** panel.
   **Expected:** the interface responds — scrolling is smooth, the progress advances,
   the page does not freeze. The extraction happens in another thread, so the main
   thread is free.
3. **Expected at the end:** the same result as before — the findings of the document,
   the same count, the same sections.

### D. The screens use the design system (and look the same)

Open each screen and look at the controls:

| Screen | What to look at |
|---|---|
| `/documents` | The table: header sticky, rows selectable, the empty state |
| `/risks` | The pentests grouped by service and version; the vulnerability table inside a pentest; the buttons of a row (ghost variant, no underline) |
| `/users` | The table of users, the form fields, the buttons |
| `/templates` and `/templates/:id` | The table, the guided form, the raw JSON mode |
| `/organization` | The members, the roles, the permissions |
| `/reports` | The indicators, the attention inbox |

**Expected:** the same look as before the change (square corners, the same spacing, the
same status badges), but now every button, field, table and panel heading comes from
the shared component. The panel headings in particular must be **identical** to each
other: they are the same component now.

### E. The pentest form keeps its dates (the only behavior change in a form)

1. Open the pentest of a document (`/risks`, expand a pentest, edit it).
2. **Expected:** the form shows *Report name*, *Owner name*, *Owner email*, *Report
   date* and *Expiration date*. The two dates are date fields (`YYYY-MM-DD`).
3. Set the **Report date** to a date and save.
   **Expected:** the value is kept and the pentest shows that date.
4. Edit it again and **clear** the Report date, then save.
   **Expected:** the value is cleared and the pentest shows no report date. The request
   still sends `report_date: null` — the API does not receive an empty string. (Check it
   in the network panel of the browser: the payload of `PUT /api/v1/risks/pentest/…`
   carries `"report_date": null`.)

### F. Deleting a report deletes its PDF response objects — **do this one last**

> This is the irreversible check: it deletes stored objects. Do it on a test
> organization, and take a backup first if the environment is not disposable
> (`docs/CLOUD-DATABASE-OPERATIONS.md`, section 3).

1. Upload a response PDF to a finding and another one to the pentest
   (`/risks` → the finding → the response files).
2. **Expected:** both files are listed and can be consulted.
3. Note the size of the `responses` bucket **before** the deletion:
   from `backend/`, `uv run python -m scripts.audit_storage_usage.py`
   (it lists the buckets, their objects and their total size, and it fails when the
   usage reaches the quota; it is read-only and it never prints a credential).
4. Delete the report.
   **Expected:**
   - the deletion succeeds and the report disappears;
   - the audit log records the deletion;
   - running the audit command again shows the objects of that report **gone** from the
     `responses` bucket, and the total size reduced accordingly.
5. **Expected on failure:** to see the failure path, make the storage answer with an
   error — the unit test
   `backend/tests/unit/test_delete_document.py::test_a_failing_response_file_stops_the_deletion_and_is_audited`
   covers it: the document is **not** deleted, the caller gets a domain error (not a
   500), and the failure is recorded in the audit log. If you want to see it by hand,
   stop the storage container (`supabase stop`) and try to delete a report with a
   response file: the report must survive.

   The exact answer of a storage outage is **503** (`service_unavailable`): the process
   has not failed, so the caller can repeat the deletion. The deletion is idempotent,
   so the second attempt completes it. Check it in the network panel: the first answer
   is 503 and the second one is 200, and after it the object is gone from the bucket.

### G. The API did not change

1. `GET /api/v1/jobs?limit=5` (with a session token).
   **Expected:** the same envelope and the same fields as before. The change is inside
   the use case: the row no longer travels to the adapter, the DTO does. The response
   must be **byte-for-byte the same shape** — no new field, no removed field, and
   `user_id`, `type` and `last_heartbeat_at` must **not** appear.
2. `GET /api/v1/risks/summary`.
   **Expected:** `open`, `overdue`, `pending_follow_ups`, `current_acceptances`,
   `requiring_attention`, `by_status`, `by_pentest` — unchanged.
3. `DELETE /api/v1/documents/{id}` against a storage that does not answer.
   **Expected:** 503 with the code `service_unavailable` in the standard envelope. It
   used to be 500; the change is that the storage outage is a temporary failure of a
   dependency, like the database timeout, and the caller can repeat the deletion.

### H. The build gates the design system

```bash
cd frontend
npm run verify:components   # 22 components checked, 19 views reviewed, no violations
npm run verify:design       # no violations
npm run build               # typecheck + both verifiers + the production build
```

**Expected:** all three succeed. If `verify:components` fails, a screen is drawing its
own button, field, table or cell.

### I. The measurement scripts

```bash
# The load of the demo: ten concurrent clients for sixty seconds
cd backend
uv run python -m scripts.load_test_api --create-user --duration 60 --concurrency 10
# Expected: "result: pass", every request with status 200, and a maximum far below 300 s.

# The real file: generate it and upload it through the calls the browser makes
cd ../frontend
node scripts/make-large-pdf.mjs --pages 100 --size-mb 30 --out ../tmp/report.pdf
node scripts/verify-large-upload.mjs --pdf ../tmp/report.pdf \
  --supabase-url http://127.0.0.1:54321 --anon-key <key> --service-role-key <key>
# Expected: "pages: 100", "uploaded: yes", "confirmed: yes", "result: pass"

# The objects that no row points at any more (the leak of the reports deleted
# before the deletion flow existed). It only reports them; --apply removes them.
uv run python -m scripts.cleanup_orphan_responses --url http://127.0.0.1:54321
# Expected: "orphans in the `responses` bucket: 0" and "result: nothing to clean"
```

> The service key has to be the `sb_secret_…` value that `supabase start` prints. The
> legacy `service_role` JWT answers 403 on the administration calls of the GoTrue.

---

## 4. What is intentionally **not** changed

Do not report these as findings:

- **The home has no configuration, no charts and no per-status counters.** That is
  ADR-79, and it stays.
- **No new route and no new screen.** The change adds components, tests, scripts and
  evidence, not screens.
- **The analysis does the same thing.** The extraction moved to a worker; the result is
  the same.
- **No new dependency in the frontend.** The grouped metrics, when they are built, will
  not bring a chart library.
- **The exports did not move.** They live in their own route (ADR-72).

---

## 5. If a check fails

1. Note the check, the screen and what you expected.
2. The pull request is **one** pull request with **18 commits**, each of them
   meaningful on its own, so the defect is traceable to one commit: `git log --oneline
   origin/main..origin/feat/verification-gates-pending`.
3. The merge is a **merge commit** (CONTRIBUTING 6.4), so it can be reverted without
   rewriting the history: `git revert -m 1 <merge-commit>`.
4. The independent verification of the deletion slice (the one irreversible check, F)
   is recorded in the pull request and in
   `odd/tasks/pending-verification-gates.md`.

---

## 6. The evidence behind each closed gate

The checklist carries the evidence on the line of each box. The commands that produce
it:

| Gate | The command that proves it |
|---|---|
| Gate 2 — no document content in the logs | `uv run pytest -q tests/unit/test_logging_privacy.py` |
| Gate 3.4 — a 100-page PDF uploads | `node scripts/verify-large-upload.mjs` (check I) |
| Gate 4 — the use cases return DTOs | `uv run pytest -q tests/unit/test_jobs_dto.py` |
| Gate 6 — no LLM call leaves the environment | `uv run pytest -q tests/unit/test_jobs_llm_boundary.py` |
| Gate 7 — WebGPU, Web Worker, components | `npm run test`, `npm run verify:components` (checks B, C, D, H) |
| Gate 8 — lifecycle, injection, cleanup, concurrency | `uv run pytest -q tests/integration` → 169 passed |
| Gate 10 — no extracted text in logs, traces, metrics | `uv run pytest -q tests/unit/test_logging_privacy.py` |
| Gate 11 — under 300 s, real file, bucket usage | check I and `uv run python -m scripts.audit_storage_usage.py` |
| Gate 13.1 and 13.5 — the response objects are deleted | check F, `tests/integration/test_delete_document.py`, `tests/integration/test_risks.py` |
