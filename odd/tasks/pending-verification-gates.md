# Pending verification gates — closing every open item in `CHECKLIST.md`

Feature branch: `feat/verification-gates-pending` (base: `main` @ `ef45eb0`).
Scope: close the 20 unchecked items and the 1 partial item of `CHECKLIST.md`, each with
evidence on the same line, and record the decisions the close requires.

## Specs

Each spec quotes the pending checklist item verbatim. A spec closes only when the
corresponding condition is verified, not when code merely exists.

- **S1** (Gate 2): "Logs contain neither document content nor extracted text"
- **S2** (Gate 3.4): "A 100-page PDF uploads successfully — verify the limit with a real 30 MB file, not a 100 KB test file"
- **S3** (Gate 4): "Each use case returns a DTO, not a raw domain entity — the new HU-10 use cases (`OpenReanalysis`, `QueryReanalysisStatus`, `CompareDocumentAnalyses`) return DTOs; this remains open because `application/use_cases/jobs.py` returns the raw job row"
- **S4** (Gate 6): "No LLM call leaves the controlled environment (verify the adapter's network configuration)"
- **S5** (Gate 7): "Without WebGPU, the UI shows an explicit message, not a later failure"
- **S6** (Gate 7): "ETL and the LLM run in a Web Worker without blocking the interface"
- **S7** (Gate 7): "Reusable components from section 10 of `docs/FRONTEND-ARCHITECTURE.md` exist in `frontend/src/components/` and are not reimplemented in views — partial: `TextField`, `Button`, and `ThemeToggle` exist and are used by both sign-in screens; the remaining inventory is created with the user story that needs it"
- **S8** (Gate 8): "A complete lifecycle test covers create → read → update → delete"
- **S9** (Gate 8): "The injection suite (SQL injection, XSS, Unicode, oversized input, wrong types) causes no 500 responses and destroys no data"
- **S10** (Gate 8): "Cleanup assertions are explicit: \"not 500\" is insufficient; the table must still exist"
- **S11** (Gate 8): "Concurrency (N simultaneous creations, N writes to one row) causes no lost writes or 500 responses"
- **S12** (Gate 10): "Extracted text appears in no logs, traces, or metrics"
- **S13** (Gate 11): "The API responds in under 300 seconds under expected load (the function's default limit)"
- **S14** (Gate 11): "The Supabase project is **not paused** for inactivity (restore it before the demo, not during it)"
- **S15** (Gate 11): "The **50 MB per-file** limit was tested with a real 100-page PDF, not a small test file"
- **S16** (Gate 11): "Usage of the 1 GB bucket is monitored so it does not fill during the demo"
- **S17** (Gate 13.1, partial): "Multiple private PDF responses per vulnerability and penetration test — association with a vulnerability is verified by `backend/tests/integration/test_risks.py::test_private_pdf_responses_are_associated_with_vulnerability_and_pentest`; association with a penetration test is implemented in that test and migration 038 is applied locally, but it still needs to run with integration environment variables set"
- **S18** (Gate 13.1): "Deleting a report also deletes its associated PDF response objects — the `responses` bucket still needs to be integrated into the safe document-deletion flow (ADR-57)"
- **S19** (Gate 13.5): "Reusable templates have documented scope and permissions (PP-27)"
- **S20** (Gate 13.5): "Deleting a report removes its PDF responses from the bucket — not implemented; do not mark attachment retention/deletion complete"

Out of scope: the deferred item `[-] JSON export is restorable` (`CHECKLIST.md:938`) stays
deferred by ADR-62; it is a decision, not pending work.

## Tasks

| ID | Specs | Work | Route | Commit |
|---|---|---|---|---|
| T1 | S3, S4 | `jobs` use case returns a DTO; prove no server-side LLM adapter and no outbound engine call | worker A | `e390758` |
| T2 | S1, S12 | Tests proving no document or extracted text reaches logs, traces, or metrics (backend `caplog` + frontend console spy) | worker A | `adf6945` |
| T3 | S8, S9, S10, S11 | Gate 8 suites: create→read→update→delete lifecycle, hostile-input injection suite with explicit cleanup assertions, concurrency suite | worker A | `7e6b211` |
| T4 | S17, S18, S20 | Deleting a report deletes its `responses` bucket objects; run the pending pentest-association integration test | worker B (high risk item 1) | `71dd02d` |
| T5 | S5 | Explicit WebGPU message on the global and analysis paths | worker C | `cdce045` |
| T6 | S6 | ETL and LLM run in a Web Worker without blocking the interface | worker C | `430b8b2` |
| T7 | S7 | Component inventory of `docs/FRONTEND-ARCHITECTURE.md` section 10 plus a check that views do not reimplement it | worker C | `9435f85` (components), `2c74417` (the screens), `8ad31f9` (the verifier) |
| T8 | S2, S15 | Generate a real 100-page PDF of about 30–50 MB and upload it through the real browser flow | parent | `ace3d7d` (the generator), `54cb00a` (the verification) |
| T9 | S13 | Load test against the running API; every request under 300 s | parent | `ace3d7d` |
| T10 | S14, S16 | Cloud project state and bucket usage against the runbook | parent | `43bfe56` |
| T11 | S19 | Decide and document the scope and permissions of reusable templates (PP-27) | parent | `11f23d4`, `4fa1edb` |
| T12 | S1–S20 | Update `CHECKLIST.md` with the evidence of every closed item; update the affected docs | parent | see the Log below |

Commit slices stay under about 400 authored changed lines. T4 is its own commit because it
carries the high-risk line. T12 is the closing slice.

**The slice boundary of the branch.** The branch carries 6,546 authored changed lines in 17
commits, so it is far above the ~400-line reviewable slice. The delivery shape is **one pull
request and one merge request for the whole branch**: several pull requests over the same
branch trigger a Vercel preview deployment on every push, and the environment is updated
again and again. The commits stay as they are, so the branch is still read commit by commit
inside the single pull request.

## Log

- **L1** (user request, translated from the original Spanish): "I need to finish all the pending gates in the checklist"
- **L2** (baseline, 2026-12-06): `uv run pytest -q` → 458 passed, 160 skipped (the integration
  suite skips without `SUPABASE_*`; it runs with the local stack's keys exported). `npm run test`
  → 506 passed. `npm run lint` → 0 errors, 9 warnings. `npm run typecheck` → clean.
- **L3** (PP-27): the human did not answer within the decision window, so the recommended
  option is taken and recorded here: **organization-scoped reusable email templates, managed by
  the holders of `risks.manage`, subject fixed by the base template, body editable**. The gate
  requires documented scope and permissions (S19), so T11 documents that decision in
  `docs/PENDING-DECISIONS.md` and the ADR table; implementing the management UI stays a
  separate proposal.
- **L4** (risk): T4 deletes stored objects in the `responses` bucket — high-risk item 1
  (irreversible effect on stored data). It needs an independent verification pass.
- **L5** (2026-12-07, resumption): the branch was resumed with the work of T1, T2, T3, T5,
  T6, T7, T8, T9 and T12 in the working tree, plus the Phase 2 documentation. The
  verification found four breakages in that work, all of them fixed before the commits:
  `ruff` RUF059 (an unused variable in `tests/unit/test_delete_document.py`), two TS2412
  in `RisksView.vue` (the form kept `null` in a field whose model is a string), and one
  `no-unused-vars` in `modelWorker.spec.ts`. The form now keeps its dates as strings and
  converts an empty string back to `null` in the payload, so the request keeps its shape.
- **L6** (2026-12-07, integration): the local Supabase stack was started and the
  integration suite ran against it. The first run failed 142 tests with a 403 on
  `/auth/v1/admin/users`: the GoTrue of the CLI 3.4.0 rejects the legacy `service_role`
  JWT for the administration calls and wants the `sb_secret_` key. With that key the
  suite is green: **169 passed**. The integration evidence of Gate 8, Gate 13.1 and
  Gate 13.5 comes from that run.
- **L7** (2026-12-07, load): the load script ran against the local API with the expected
  load of the demo, ten concurrent clients for sixty seconds: **2,277 requests, every one
  with status 200, p50 0.253 s, p95 0.437 s, maximum 0.788 s** against the 300 s limit.
- **L8** (2026-12-07, real file): `make-large-pdf.mjs` generated a real PDF of 100 pages
  and 30.06 MiB, and `verify-large-upload.mjs` uploaded it through the calls the browser
  makes: registered, uploaded to the private bucket, confirmed, and read back with a
  signed URL (`result: pass`). The file picker of the browser was not driven; the calls
  are the ones the browser makes.
- **L9** (2026-12-07, cloud): `supabase projects list` reports the project `risk-app` with
  the status `ACTIVE_HEALTHY`, so it is not paused for inactivity.
- **L10** (2026-12-07, defect): the verifier of the component inventory read the tables of
  the subsections 10.1, 10.2 and 10.3 as if they were inventory rows, and it failed with
  ten phantom components. It now reads only the inventory table of the section.
- **L11** (2026-12-07, pause): the human asked to finalize what the branch already
  implements and to pause the work to take a request with a higher priority. Every task of
  this document is committed, every gate of `CHECKLIST.md` carries its evidence, and the
  items that no local check can close are closed by the cloud and by the real-file
  verifications above. Nothing of the branch is left uncommitted.
- **L12** (2026-12-07, native review): receipt-driven development is on, so the branch was
  offered to the native review. Two facts, both provider-owned:
  1. The **whole-branch candidate** (`ef45eb0..b1b006b`, 17 commits, 6,546 lines, 57 paths)
     cannot be reviewed as one transaction: the native preflight stops it with
     `lens_context_budget_exceeded`, because the complete reviewer evidence of the range
     exceeds its context budget. No authority was created, and the same candidate cannot
     succeed on a retry. The branch therefore has to be reviewed as a chained sequence of
     smaller candidates, one per slice, which is the same delivery shape the branch already
     has.
  2. The **high-risk slice** `71dd02d` (the deletion of the PDF response objects, risk item
     1) was started as its own candidate — the native preflight accepted it and reached the
     consent stage — and the host resolved the consent as **declined** for that candidate.
     No lineage was created and no authority was burned.

  The native review never replaces the verification the tier requires, and the escalation
  of item 1 keeps it: an independent verifier runs over the same slice. The delivery of the
  branch stays under ordinary repository policy, and publishing it is the human's decision.
- **L13** (2026-12-07, delivery shape): the human decided the delivery: **one pull request
  and one merge request for the whole branch**. Several pull requests over the same branch
  make Vercel rebuild a preview deployment on every push, so the environment is updated
  again and again. This replaces the chained pull requests that the size of the branch
  suggested. The commits are not squashed: the seventeen commits stay, so the single pull
  request is still read commit by commit. The consequence for the native review is that the
  branch cannot be one review transaction (L12): the review runs over the smaller
  candidates, one per commit, inside the same pull request.
- **L14** (2026-12-07, independent verification of T4): the independent verifier finished
  the slice `71dd02d` with probes against the local stack. The verdict: the objects are
  really deleted (verified), the isolation holds (verified in the code and in the policy,
  but without a committed test), and **the transaction boundary is not sound**: the
  objects are deleted one by one outside the database, so a failure in the middle leaves
  a row pointing at an object that is already gone. It also found that the deletion
  answered 500 for a storage outage — a re-wrapped domain error, which `SKILL.md` 12.6
  forbids — and that no committed test covered the failure path or the isolation of the
  response objects.
- **L15** (2026-12-07, the fixes of L14): the human asked for every necessary fix before
  the pull request is merged. Four things changed:
  1. **The error keeps its semantics.** A storage outage answers 503
     (`service_unavailable`) and a denied policy answers 403, like the timeout of the
     database of the same branch. The domain error is no longer re-wrapped as a generic
     500.
  2. **The deletion is idempotent and repeatable.** An object that is already gone counts
     as deleted, so a failed attempt leaves the report alive and the second attempt
     completes it. The unit and the integration tests prove it.
  3. **The failure path and the isolation have committed tests**: the report survives a
     storage outage, the failed attempt is in the audit log, the retry completes the
     deletion, and another organization reaches neither the report nor the objects.
  4. **The objects that no row points at any more** — the leak of the reports deleted
     before the flow existed, which no user could remove — are found and removed by
     `backend/scripts/cleanup_orphan_responses.py`, read-only by default.

  The limitation that remains, and it is inherent to deleting objects outside the
  database: between a failed attempt and its retry, a row can point at an object that is
  already gone, and the download of that file answers 404. Nothing is lost silently — the
  report survives, the failure is audited, and the retry completes the deletion. The
  objects that a deletion removes are hard-deleted: they are not recoverable.
