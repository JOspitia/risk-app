# Implementation Plan — From Analysis to Risk Management

> What remains for Risk-app to work like the example provided by the client: a vulnerability
> report is ingested, the model reads it, and the risks are managed.
>
> **Date:** 2026-11-29
> **Branch:** this document is the roadmap. Each block is implemented on its own
> branch, with its user story and PR.
> **Client material:** `docs/synthetic/Synthetic_Vulnerability_Assessment.pdf`

---

## 1. What this plan covers

The project can already read a PDF, extract text, analyze it in the browser, and persist the
result. How to manage that result is also specified (HU-13).

What remains is **the complete workflow**, organized by this plan:

1. HU-11, extraction templates, is already integrated into `main` (PR #45).
2. Close HU-12, document deletion, in `feat/hu-12-document-deletion`.
3. **Prepare a provisional template** based on page 3 of the sample PDF. It is not
   a client-approved template or rubric; that limitation is tracked in PP-13.
4. Implement risk management (HU-13) using the same PDF as a synthetic fixture.
5. Verify the entire workflow end to end with the sample PDF.

This plan has three sources:

| Source | Contribution |
|---|---|
| What is already built (HU-01 through HU-11) | The foundation for further work |
| The `vulnerability-tracker` prototype and its analysis | The risk-management model (HU-13) |
| `docs/synthetic/Synthetic_Vulnerability_Assessment.pdf` | The actual shape of the document to analyze |

---

## 2. Current status

### 2.1 Completed and verified

| HU | Deliverable | Status |
|---|---|---|
| HU-01 | Access and session | Merged (`main`) |
| HU-02 | Roles and permissions | Merged |
| HU-03 | User administration | Merged |
| HU-04 | AI engine configuration | Merged |
| HU-05 | Device compatibility and model download | Merged |
| HU-06 | Document upload and archiving | Merged |
| HU-07 | Document analysis (ETL + Map-Reduce) | Merged |
| HU-08 | Job tracking | Merged |
| HU-09 | Results query and download | Merged |
| HU-10 | Reanalysis with the current template | Merged (PR #42) |
| HU-11 | Versioned extraction templates | Merged (PR #45) |
| HU-13 | **Management of extracted risks** | **Specified** (PR #43), implementation started from `feat/hu-13-gestion-risks-implementacion` |

The backend suite has **314 non-integration tests** and the frontend suite **300**, all passing, along with
`ruff`, `mypy`, `lint-imports`, typecheck, and the design verifier.

### 2.2 In progress

**HU-12 (deletion of a document and its archive)**: integrated into `main` through PR #46
(`ac37ed8`). Migration 030 was applied to local Supabase; it has not been applied to the
remote project. Two integration tests, 323 non-integration backend tests, 305 frontend tests,
lint, build, Ruff, mypy, and lint-imports passed.

### 2.3 Specified, not started

- **HU-13** (risk management): written and merged. It closes **PP-15** and activates
  **Gate 13** in the checklist, which was waiting for that answer.

---

## 3. What the client's document says

Read with `pypdf` and the same `pdf.js` used by the pipeline. It has **10 pages** and is a
**synthetic** pentest report ("Northstar Cyber Advisory Services", "Orion Customer Portal
Security Review", fictional client "ExampleCo"), marked on every page as
`SYNTHETIC SAMPLE - NOT REAL`. In other words: **ideal test material**, with no real data and
no privacy risk.

### 3.1 Its structure

| Page | Contents |
|---|---|
| 1 | Cover: title, client, date, status ("Training / demonstration only"), and notice that everything is fictional |
| 2 | Overview: executive summary (6 findings: 1 Critical, 2 High, 2 Moderate, 1 Low), objective, severity chart, and scope |
| **3** | **Findings Summary: the findings table** (primary source for C.1 through C.6) |
| 4 to 9 | One page per finding, with the same structure: `C.x` title, `Risk:`, `CVSS Score:`, `Location:`, Description, Business Impact, Recommendations (bullets), References (CWE/OWASP), Illustrative Evidence |
| 10 | Appendix: severity scale (score -> severity, with rationale) |

### 3.2 Page 3: the findings table

This is the section identified by the requester: **the table on page 3 is what will be analyzed**.
Its columns are exactly those of the reference prototype:

| # | Finding Title | Score | Description | Recommendation |
|---|---|---|---|---|
| C.1 | Broken object-level authorization in invoice API | 9.1 Critical | A user could access another tenant's invoice metadata... | Enforce server-side tenant ownership checks... |
| C.2 | Password-reset tokens not invalidated after use | 8.1 High | A reset token remains valid for a short period... | Make reset tokens single-use, short-lived... |
| C.3 | Administrative export lacks role enforcement | 7.4 High | An authenticated basic user can request... | Use deny-by-default authorization... |
| C.4 | Secrets stored in CI variables with excessive scope | 5.9 Moderate | A build token is available to more pipelines... | Replace shared tokens with short-lived... |
| C.5 | Container image runs as root | 4.8 Moderate | The application process uses the root user... | Run as a dedicated non-root user... |
| C.6 | Verbose error responses disclose implementation detail | 2.7 Low | Unhandled errors reveal internal class names... | Return generic client errors... |

### 3.3 What is and is not extracted

This is the distinction between extraction and management, and **PP-13** sits at this boundary:

| Data | Source | Status |
|---|---|---|
| Finding code (`C.1`) | Page 3 table | **Extracted** |
| Title | Table and detail page | **Extracted** |
| Score (CVSS: 9.1, 8.1, ...) | Table | **Extracted** |
| Severity (Critical, High, ...) | Table and appendix scale | **Extracted** (not invented: the score is in the document) |
| Description and recommendation | Table | **Extracted** |
| Location, impact, references, evidence | Pages 4 to 9 | **Extracted** |
| **Risk state** | Not in the PDF | **Defined by a person** (HU-13) |
| **Owner** | Not in the PDF | **Defined by a person** (HU-13) |
| **Target date** | Not in the PDF | **Defined by a person** (HU-13) |
| **Acceptance decision** | Not in the PDF | **Defined by a person** (HU-13) |

> This matches the prototype analysis: "the owner, target date, and acceptance decision: none
> of the three are in the PDF." Therefore, management cannot be an analysis step; it is a
> separate phase that acts on the analysis output.

### 3.4 The severity rubric (the appendix)

Page 10 provides the scale and its rationale:

| Score | Severity |
|---|---|
| 9 - 10 | Critical |
| 7 - 8.9 | High |
| 5 - 6.9 | Moderate |
| 1 - 4.9 | Low |

> The document itself says this scale is "illustrative" and **not** Appgate's approved
> methodology. The client defines the actual rubric (**PP-13**). What can be settled now:
> **the score is in the document**, so severity is derived from a read number, not a
> classification invented by the model. This is the risk identified by the prototype analysis:
> "an LLM that says 'High' without defining what 'High' means produces invented numbers
> that look like a classification."

### 3.5 What the pipeline currently sees on page 3

Verified by running the frontend's same `pdf.js` against the PDF:

```text
B   Findings Summary  The following table summarizes the fictional findings...  #   Finding
Title   Score   Description   Recommendation C.1 Broken object-level authorization in
invoice API 9.1 Critical  A user could access another tenant's invoice metadata by changing
a record identifier. Enforce server-side tenant ownership checks for every object request.
C.2   Password-reset tokens not invalidated after use   8.1 High  ...
```

**The table arrives flattened**: `pipelinePdf.ts` concatenates `pdf.js` items with spaces and
discards coordinates (`pageText` uses only `str` and `hasEOL`).

It is recoverable—each row starts with its `C.N` code—but **fragile**: the model must
infer where one cell ends and the next begins, and an error can mix one finding's recommendation
with the next finding's description.

**The good news**: `pdf.js` does provide coordinates (`transform[4]` = x,
`transform[5]` = y), and on this page the table cells **align in columns**
(header at x = 52, 82, 194, 246). The ETL can reconstruct the rows if needed.

---

## 4. The plan, by block

### Status as of 2026-11-30

| Block | Scope | Status |
|---|---|---|
| 0 | Close HU-11 (templates) | **Done** (PR #45) |
| 1 | This client's template (PP-13) | **Partially done**: the seeder `backend/scripts/seed_sample_templates.py` creates five sample templates derived from the page 3 table. The **golden fixture** for the six findings and **manual verification** remain |
| 2 | The table in ETL (reconstruct rows using `pdf.js` `x`/`y`) | **Pending**, only if the proof test fails (try path A first) |
| 3 | HU-13: risk management | **Done** (PR #47), with the UI and API messages in English (ADR-60) |
| 4 | HU-12: deletion | **Done** (PR #46) |
| 5 | Export and email (Gates 13.4 and 13.5) | **Pending**: two separate user stories |

**Only one item remains**: **end-to-end manual verification** with the client's PDF and the
on-device engine (the "proof test" in section 5). Everything else has automated tests.

### Block 0 — Close HU-11 (complete; PR #45)

| # | Task | Location |
|---|---|---|
| 0.1 | Schema-validation coverage | `backend/tests/integration/test_templates.py::test_schema_error_is_not_saved_and_identifies_construction` |
| 0.2 | Unit tests for template persistence | `backend/tests/unit/test_template_repository.py` |
| 0.3 | Integration tests against local Supabase | `backend/tests/integration/test_templates.py` |
| 0.4 | PR integrating HU-11 into `main` | PR #45 |

**Why first**: HU-13 uses the template version (`template_version`) for comparison, and
HU-10 already compares it. Without HU-11 merged, analysis uses the generic template and
there is no version to compare.

### Block 1 — This client's template (PP-13 advances) (partially done; seeder exists, fixture remains)

The engine receives the template to build the prompt and JSON Schema. Today's template
("Generic v1", with `risk_field_1` and `risk_field_2`) is not suitable for a vulnerability report.

| # | Task | Location |
|---|---|---|
| 1.1 | Define the provisional JSON Schema for the "Vulnerability Report" template, using the page 3 table as the primary source | new migration (seed) |
| 1.2 | Write the instruction: page 3 as the findings source; pages 4-9 as details; page 10 as an unapproved synthetic rubric | same migration |
| 1.3 | Seed it in `supabase/seed.sql` and the migration (as "Generic v1" was in 021) | `supabase/seed.sql`, migration |
| 1.4 | Fixture with the **6 expected findings** (code, title, score, severity) | `backend/tests/fixtures/` |
| 1.5 | Verify C.1..C.6 and literal scores/severities with a fixture and manual run; do not assume deterministic LLM output in unit tests | contract/fixture tests + local manual verification |

**Proposed JSON Schema** (fields extracted from the document; the contract's `data`):

| Field | Type | Source |
|---|---|---|
| `code` | string | The table's `#` column |
| `score` | number | The `Score` column (9.1, 8.1, ...) |
| `severity` | string (enum) | The word in the `Score` column (Critical, High, Moderate, Low) |
| `description` | string | The `Description` column |
| `recommendation` | string | The `Recommendation` column |
| `location` | string | `Location:` on the detail page |
| `impact` | string | `Business Impact` |
| `references` | string | `References` (CWE-639, OWASP API1:2023, ...) |
| `illustrative_evidence` | string | `Illustrative Evidence` |
| `service` | string nullable | Detail `Location` only when it unambiguously identifies a service |
| `service_version` | string nullable | Only when the report explicitly attributes that version to the finding's service |

> **Management fields do not belong in the template.** `status`, `assignee`, `target_date`, and
> `decision` are not in the PDF: a person defines them, and they belong to HU-13. If included in
> the template, the model would have to invent them.

**The instruction** (used to build the prompt) must state at least:

- The findings table is on **page 3** and is the source of the findings list.
- Each row starts with a code of the form `C.N`: this is the risk key.
- Severity comes from the word accompanying the score, and the score must not be changed.
- Pages 4 through 9 expand on each finding; they are not new findings.

### Block 2 — The table in ETL (1 day, optional but recommended)

The table currently arrives flattened (3.5). Two paths:

| Path | Cost | Risk |
|---|---|---|
| **A. Instruction only** | None: the instruction says "one row per finding, in table order" | The model may mix cells across rows |
| **B. Reconstruct the table in ETL** | Preserve `pdf.js` `x`/`y` and group by column in `pipelinePdf.ts` | Changes ETL, on which all analyses depend |

**The recommendation is to try A first and B only if the proof test fails.** B is a real
pipeline improvement, but it is the most delicate ETL path and should not be mixed with the rest.

### Block 3 — HU-13: risk management (complete; PR #47)

The user story is written and merged ([PR #43](https://github.com/JOspitia/risk-app/pull/43)).
Implementation is divided into blocks, each on its own branch:

| # | Block | Includes | Affects |
|---|---|---|---|
| 3.1 | **Data model** | `risks` and `risk_history` tables, migration **031**, **ADR-58**, `risks.manage` permission in the matrix, backfill of existing analyses, and atomic `upsert` in `save_analysis` | `supabase/migrations/`, `domain/`, `adapters/` |
| 3.2 | **Rules and validations** | The three rules (overdue, active acceptance, needs follow-up) in pure code, and close/accept validations | `domain/services/`, `application/use_cases/` |
| 3.3 | **HTTP** | Seven endpoints, resources, and providers | `adapters/http/` |
| 3.4 | **Design system components** | `DataTable`, `TableColumn`, `Toolbar`, `Pagination`, and `MetricCard`: required by the design inventory and implementation status is tracked in the frontend | `frontend/src/components/` |
| 3.5 | **The four screens** | `/reports` (`risk-summary`), `/risks` (`risks`), `/follow-ups` (`risk-follow-ups`), `/acceptances` (`risk-acceptances`) | `frontend/src/views/`, `router/` |
| 3.6 | **Manual verification** | The test workflow in section 5, when a local WebGPU-compatible model is available | Visual execution pending |

> **Migration and ADR numbering**:
> Migrations **027** (HU-10), **029** (HU-11), **030** (HU-12), and **031** (HU-13).
> ADRs: **48-49** (HU-10), **50-53** (HU-11), **55-57** (HU-12 and related work), and
> **58** (HU-13). Number 54 was reserved by an earlier plan but was not recorded.
> Supabase CLI tracks migrations by numeric prefix: if two migrations share a number, the second
> is skipped **silently**.

### Block 4 — HU-12, deletion (complete; PR #46)

The endpoint first deletes the Storage object using the actor's JWT and, only if Storage confirms
it no longer exists, calls the RPC that cleans up dependencies, preserves the tombstone, and records
the audit entry in one transaction. The user story includes explicit UI confirmation and tests for
owner/administrator permissions and Storage failures.

### Block 5 — Phase 2 left open by the gate (later)

**Gate 13.4** (CSV export and JSON backup) and **Gate 13.5** (email to the owner) are
"deferred to phase 2," and each gate requires **its own user story**: what is exported, who
can do it, whether it is logged, and how spreadsheet formulas are escaped for the
recipient. These are two additional user stories, not part of this one.

---

## 5. Test workflow (the proof test)

One end-to-end test with the client's PDF demonstrates that the plan works:

1. **Upload** `Synthetic_Vulnerability_Assessment.pdf` from the browser (HU-06).
2. **Analyze it** with the "Vulnerability Report v1" template (block 1).
   - **Expected**: 6 risks, with codes `C.1` to `C.6`, scores 9.1, 8.1, 7.4, 5.9,
      4.8 and 2.7, and severities Critical, High, High, Moderate, Moderate, and Low.
   - **If fewer than 6 appear**: the flattened table is the problem (3.5). Choose between
     paths A and B in block 2.
3. **Manage** the risks (block 3):
   - Set `C.1` to `in_remediation` with an owner and target date.
   - Accept `C.3` with a decision and expiration date.
   - Close `C.6` **with** the closure-validation note.
   - Try to close `C.2` without a note: the backend responds with 422.
   - Record a follow-up for `C.4`.
4. **Verify the rules**:
   - `C.1` with a past date appears as overdue.
   - `C.3` with active acceptance does **not** appear in the follow-up queue.
   - `C.4` with a follow-up this month does **not** appear in the queue.
   - `C.5` (no date) appears in the follow-up queue.
5. **View the summary**: the four indicators, the attention-required panel, and
   portfolio status across all six states.
6. **Reanalyze** the document with the changed template (HU-10) and verify that management
   data survives: state, owner, and notes remain unchanged.

---

## 6. Risks and open questions

| # | Risk or question | Consequence | Response |
|---|---|---|---|
| 1 | **Flattened table** confuses the model | Five risks appear, or codes are mismatched | More precise instruction (path A) or reconstruct the table in ETL (path B) |
| 2 | **Client's actual rubric** | The PDF says its scale is illustrative and not Appgate's methodology | **PP-13**: the template uses the document's scale, and the client's scale is requested |
| 3 | **Ten-page analysis** with a 3B model | Takes minutes, with a long wait | The engine already reports progress (HU-08). The 10-page PDF is the timing test case |
| 4 | **Management without a visual form** | V1 requires manual JSON editing, without drag and drop | Out of scope by HU-11 decision |
| 5 | **Missing design system components** | New screens need them | Build in block 3.4, following the design document |
| 6 | **Numbering across branches** | Two migrations share a number, and the second is silently skipped | Section 4 table |
| 7 | **PP-15 and PP-13** | PP-15 is closed (the result has a lifecycle). PP-13 remains open: the client defines template fields | The block 1 template is an **assumption**: document it and review with the client |
| 8 | **Export and email** | The gate requires them and they are deferred | Two separate user stories, later |

---

## 7. Where to find each item

| Item | Location |
|---|---|
| Client PDF | `docs/synthetic/Synthetic_Vulnerability_Assessment.pdf` |
| Reference prototype | `https://github.com/Mugetsuop/vulnerability-tracker.git` |
| Prototype analysis | `docs/VULNERABILITY-TRACKER-REFERENCE-ANALYSIS.md` |
| Risk-management user story | `docs/HU/HU-13-RISK-MANAGEMENT.md` |
| Gate awaiting this phase | `CHECKLIST.md`, Gate 13 |
| Result contract | `docs/ANALYSIS-RESULT-CONTRACT.md` |
| PDF severity scale | Page 10 (Appendix, D.1) |
| PDF findings table | Page 3 (B, Findings Summary) |
| Chunking golden fixtures | `the shared chunking golden fixture` |
| ETL | `frontend/src/services/pdfPipeline.ts`, `frontend/src/services/textPipeline.ts` |
| Prompt and JSON Schema | `frontend/src/services/analysisPipeline.ts` |
| Backend result validation | `backend/app/domain/services/analysis_validation.py` |

---

## 8. Traceability

- **HU**: HU-11 (merged, PR #45), HU-12 (merged, PR #46), HU-13 (block 3)
- **PP**: PP-13 (this client's template), PP-15 (closed: the result has a lifecycle)
- **Gate**: Gate 13 (activated by HU-13), Gate 6 (ETL and LLM)
- **ADR**: ADR-25 (analysis history), ADR-30 (403 without permission), ADR-34 (editing a
  template creates a version), and ADR-58, which closes block 3.1
- **RF**: RF-11 (templates), RF-26 through RF-28 (management)
- **Reference**: `docs/VULNERABILITY-TRACKER-REFERENCE-ANALYSIS.md`
