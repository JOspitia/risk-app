# HU-13 — Management of Extracted Risks

## Header

- **HU ID:** `HU-13`
- **Date:** 2026-11-30
- **Status:** Audited on 2026-12-02. Focused HU-13/dependency checks pass (101 backend unit tests, 5 backend integration tests, and 23 frontend tests). Full visual validation, email-failure coverage, transport-level export verification, and custom reusable templates (PP-27) remain pending. See section 10 for criterion-level evidence and gaps.
- **Covers:** RF-26 through RF-31 (decided; PP-27 remains open for custom template administration)
- **Related ADRs:** ADR-34 (editing a template creates a new version), ADR-25 (reanalysis preserves the previous analysis), ADR-15 (the result is JSON containing per-chunk summaries plus an executive summary, delivered through a DTO), ADR-30 (403 without permission, 404 when the row does not exist), ADR-54, ADR-61, ADR-65, ADR-67, ADR-69, ADR-70, ADR-71, and ADR-72 (reports, follow-ups, attachments, organization-wide visibility, management views, the history timeline, and the summary prioritization)
- **Closes:** PP-15 (whether analysis results have a lifecycle or are read-only) — **closed: they have a lifecycle**, by customer decision
- **Based on:** `docs/VULNERABILITY-TRACKER-REFERENCE-ANALYSIS.md` (analysis of the reference prototype `vulnerability-tracker`)
- **Blocks:** none
- **Blocked by:** HU-07 (analysis produces risks), HU-09 (results query), HU-11 (the template defines the fields to extract)

---

## 1. Title and description

**Title:** HU-13 — Management of Extracted Risks

**Description:** The product can already read documents and return vulnerabilities with their evidence. This story allows them to be grouped into versioned pentests, managed, and followed up per pentest, with email communication and response documents associated with each vulnerability.

This story introduces the **management phase**: a risk stops being a row in a `jsonb` and becomes
an entity with a **lifecycle**. It is assigned an owner and target date, accepted or closed, and
followed up. The analysis result stops being a snapshot and becomes something people work on.

**Interface terminology:** report findings are presented as **vulnerabilities**. The application uses a pentest as a versioned grouping of a service assessment and its vulnerabilities; it is not a new file type. Existing technical identifiers (`risks`) remain out of the interface.

The user-visible text in this story is presented in English at the customer's request. Language
selection and its catalogs will be implemented in a later story.

The shape of this management workflow is not invented: it comes from the **reference prototype**
provided by the user (`vulnerability-tracker`, a pentest GRC) and the analysis
already written in `docs/VULNERABILITY-TRACKER-REFERENCE-ANALYSIS.md`. Its **ideas** and
**business rules** are used; its code is not copied because it is a local prototype without
authentication, multi-user support, or auditing, all of which this product has.

What this story adds given the customer's updated context:

1. The **versioned pentest**, associated with a service, owner, source documents, and vulnerabilities.
2. Manageable vulnerabilities with their append-only history.
3. **Follow-up per pentest**, including one or more vulnerabilities and repeatable without limit or automatic cadence.
4. Optional email delivery of a saved follow-up to one or more recipients, with a base template and the ability to create custom templates.
5. Upload of external PDF responses, multiple per pentest or vulnerability, visible from `/follow-ups`.
6. The portfolio summary, pentest/vulnerability, pentest follow-up, and acceptance screens.

What it **does not** include, and why, is in section 2.

---

## 2. Scope and out of scope

### In scope

| # | Capability |
|---|---|
| 1 | A pentest groups a service assessment/version, owner, source documents, and vulnerabilities |
| 2 | A document is associated with a pentest when uploaded; extracted vulnerabilities are associated with that pentest |
| 3 | Vulnerabilities retain their lifecycle; reanalysis **updates** the extraction without losing their management data |
| 4 | Change a risk's status, with the validations required by the domain |
| 5 | Assign an owner, target date, and acceptance decision |
| 6 | Record follow-ups per pentest, selecting multiple vulnerabilities; each record is dated and append-only |
| 7 | Generate email from a base template with the report name, finding IDs/titles, and pentest/owner details; allow custom templates |
| 8 | Optionally send the saved follow-up to one or more addresses |
| 9 | Upload multiple response PDFs and associate them with a pentest or vulnerability; show them with their date in `/follow-ups` |
| 10 | Portfolio summary, presented as a section of the vulnerability summary (ADR-79 retired its standalone route) |
| 11 | `/risks` lists pentests; selecting one displays its vulnerabilities |
| 12 | `/follow-ups` lists pentests requiring follow-up and allows selecting vulnerabilities and reviewing their response documents |
| 13 | Acceptance inbox, with expiration date |
| 14 | Create a new pentest or clone another as the next version (`n+1`) |
| 15 | Download general or detailed reports from `/vulnerability/reports`, in Excel, JSON, or CSV, limited to vulnerabilities visible to the account |
| 16 | Edit the selected pentest's metadata, including owner and dates |
| 17 | Attach and consult private support PDFs for an acceptance from `/acceptances` |

Score and severity are shown in the list if extracted by the template. They do not determine
prioritization or metrics: the synthetic PDF's scale is not an approved rubric for prioritizing
real vulnerabilities.

### Out of scope

| # | Out of scope | Tracked in |
|---|---|---|
| 1 | Custom reusable email templates | PP-27 remains open: scope, permissions, and editable fields are undefined |
| 2 | Automatic email notifications | Sending is manual and optional when saving a follow-up; there are no scheduled sends |
| 3 | Catalog of pentest methodologies/types and audit workflow | These concepts have not been defined; the system manages a service/version assessment and its findings |
| 4 | Severity and CVSS as fixed columns | They are template fields; they are displayed generically and are never invented |
| 5 | **Delete** a risk | A risk comes from an analysis: deleting it desynchronizes evidence management. The prototype allows it; this product does not. If the current analysis no longer produces it, the risk leaves the current list (it remains in history) |
| 6 | In-app notifications | Not requested; follow-up email is an explicit action |
| 7 | Severity as a **summary grouping criterion** | Depends on PP-13: without a rubric, “critical and high” are numbers that look like a classification. The summary counts our own metrics (open, overdue, pending follow-ups, current acceptances) |
| 8 | Share a risk across organizations | There is no risk-sharing model. Scope follows the document, which already has one |

---

## 3. Blockers and dependencies

### What BLOCKS this story

- **HU-07** (analysis): without analysis, there are no risks to manage.
- **HU-09** (results query): portfolio visibility rules are those of the document list
  (organization-wide by default; the own-documents filter remains available).
- **HU-11** (template): the template defines the extracted fields, and that template is versioned. Management does not define extracted fields; it displays them.

### What this story BLOCKS

- Implementation of report history, pentest follow-up, email, and response documents until PP-24 through PP-27 are closed and the model/API ADR is approved.
- Email to the owner depends on the primary owner and recipient records, not only on an individual vulnerability owner.

---

## 4. Variables and configuration

| Parameter | Default | Note |
|---|---|---|
| `risk_statuses` | 6 states | Those in the prototype: open, in_remediation, pending_retest, pending_validation, accepted, closed. See section 5 |
| `acceptance_expiration_days` | `[PROPOSED]` | How long a risk acceptance remains valid. `[PENDING]`: depends on the customer. **Applied assumption:** a person sets the date (`target_date` field); there is no default period |
| `closure_validation_required` | false | Whether closing also requires written closure validation. **Applied assumption:** closing requires a note (the prototype requires it) |
| `pentest_due_date` | User-entered | Entered manually when registering the pentest; not calculated from the report date or a periodicity |

---

## 5. Assumptions

1. **A risk has a lifecycle.** This closes **PP-15**, which asked whether “the analysis result has a lifecycle (status, owner, date, decision) or is read-only.” The customer decided that it has a lifecycle. This story therefore changes the data model and requires an ADR.

2. **Analysis is evidence; management is state.** The `jsonb` in `document_analyses` is untouched: it is what the engine produced. Management lives in its own tables. Reanalysis (HU-10) can therefore **update** a risk's extracted data without losing its management data.

3. **The risk `key` is its identity within a document.** The result contract states: “Each risk has a key that **does not change** across analyses of the same document.” The managed entity is therefore identified by **(document_id, key)**: a risk remains the same risk even when the document is reanalyzed.

4. **Statuses are those of the prototype**, using their defined names:

    | Status | Meaning |
   |---|---|
    | `open` | newly detected |
    | `in_remediation` | work is in progress |
    | `pending_retest` | fixed, verification pending |
    | `pending_validation` | the owner validates closure |
    | `accepted` | risk is accepted |
    | `closed` | closed |

5. **Anyone with permission can change the status**, subject to domain validation. The prototype
   has no roles and allows changing status from a dropdown. Here, permission determines **who**
   (not everyone can), but **which** transition is unrestricted: there is no state machine of
   permitted transitions because the domain has not defined one, and adding one would be invention.

6. **Expiration and acceptance rules** apply to the risk's management fields:

   ```text
     is_overdue = status != 'closed' AND target_date < today
     is_acceptance_current = status == 'accepted' AND decision AND target_date >= today
     needs_follow_up = status != 'closed' AND NOT is_acceptance_current
   ```

    The pentest expiration date is entered manually. A next follow-up date is neither calculated
    nor inferred from it; an accepted risk retains its own acceptance expiration date.

7. **Closing requires closure validation.** Acceptance requires a **decision and expiration date**.
   These rules ensure that “closed” is not a consequence-free click and that an acceptance is not
   eternal. The prototype requires them; this system enforces them in the **backend**, not only
   in the form.

8. **History is append-only.** Every status change, follow-up, and decision is recorded and
   **cannot be edited or deleted**. It is a log of human decisions about a result, distinct from
   `job_activities`, which logs the pipeline.
   In the interface it is presented as an informative timeline, with the previous and new
   statuses, the actor's visible display name, the date, and the note. The extracted severity
   can be shown as reported data, but it does not determine priority without a rubric approved
   by the customer (PP-13).

9. **The initial status is `open`.** A newly detected risk is not accepted or closed and has no owner.

10. **A risk is created with the analysis.** There is no “new risk” screen: a risk that did not
    come from an analysis is not a risk. Engine errors are corrected by reanalysis (HU-10), not manually.

11. **Severity is not produced by the LLM without a rubric.** If the customer's template defines
    a severity field, it is displayed; otherwise, there is no severity. “An LLM that says ‘High’
    without defining what ‘High’ means produces invented numbers that look like a classification.”

12. **Each pentest represents an assessment/version of a service.** The same service can have pentests on different dates with different vulnerabilities. Creating one from another creates version `n+1` and copies the necessary pentest metadata, but not vulnerabilities: a new document is uploaded and analyzed, and its findings are associated with the new pentest. The exact scope of copied metadata remains [OPEN] in PP-24.
13. **Each uploaded document is associated with a pentest**, and its extracted vulnerabilities are associated with that assessment. Whether a pentest can have multiple source documents remains [OPEN] in PP-25.
14. **Follow-up belongs to the pentest**, not an individual vulnerability. Each follow-up can include multiple vulnerabilities and can be repeated without limit. No cadence is scheduled or calculated; the user enters the pentest expiration date manually.
15. **External responses are uploaded as PDFs and associated with a pentest or vulnerability.** Multiple documents are allowed at both levels, and the upload date is displayed.
16. **Email is optional and sent after saving a follow-up.** A sending failure does not roll back the follow-up. The base template is titled `Follow-up - {report_name}` and includes the selected vulnerabilities and pentest/owner details; the scope for creating/administering custom templates remains [OPEN] in PP-27.

---

## 6. Data model

The `risks`/`risk_history` schema is extended with tables for shared follow-ups and PDF responses. The implemented persistence model comprises:

- **Report/pentest**: service (required), service version (required), assessment name (required), owner name/email (required), official report date (optional), and user-entered expiration date (no automatic calculation).
- **Source document**: uploaded document associated with the pentest; cardinality to be defined in PP-25.
- **Pentest vulnerabilities**: relationship between the pentest and extracted findings, preserving analysis evidence.
- **Pentest follow-up**: author, generated note/body, date, selected vulnerabilities, recipients, and email sending status/date.
- **Response documents**: PDF metadata in private Storage, associated with a pentest or vulnerability, with uploader and date.
- **Email templates**: the base template is defined; storage, editing, and permissions remain open in PP-27.

> The closed cardinality is one report per PDF document (PP-25). Migrations 032–035 materialize this model and apply RLS; the finding relationship remains `risks.document_id`.

```sql
-- The manageable risk. Identity is (document_id, key): the risk key is
-- stable across analyses of the same document (assumption 3).
risks
  id                  uuid primary key default gen_random_uuid()
  document_id         uuid not null references documents(id) on delete cascade
  analysis_id         uuid references document_analyses(id) on delete set null
  key                 text not null
  title               text not null
  description         text
  confidence          text                     -- high | medium | low (from analysis)
  evidence            jsonb                    -- {pages, quote} (from analysis)
  data                jsonb not null default '{}'   -- fields defined by the template
  detected_in_analysis boolean not null default true
  status              text not null default 'open'
  assignee            text
  target_date         date
  decision            text                     -- null | 'acceptance' | 'remediation'
  decision_at         date
  notes               text
  created_at          timestamptz not null default now()
  updated_at          timestamptz not null default now()
  unique (document_id, key)

-- Append-only history: each status change, follow-up, or decision.
risk_history
  id                uuid primary key default gen_random_uuid()
  risk_id            uuid not null references risks(id) on delete cascade
  user_id            uuid references auth.users(id)
  type              text not null            -- follow-up | status | decision | note
  note              text
  previous_status   text
  new_status        text
  created_at        timestamptz not null default now()
```

**How risks are created.** The `save_analysis` RPC (migration 021) persists the
analysis in a single transaction (ADR-29, HU-07). This story **extends** it: in the same
transaction, it performs `insert ... on conflict (document_id, key) do update` for the risks in
the result, updating **only extracted fields** (title, description, confidence,
evidence, data, `analysis_id`). Management fields (status, owner, target date,
decision, notes) are **not touched**: reanalysis (HU-10) updates what the engine extracted and
preserves what the user decided.

> **Why upsert instead of delete and insert.** If reanalysis no longer produces a
> risk, its row is **retained**: the risk still exists as a managed risk; what
> changes is that the current analysis no longer produces it. The screen marks it as such instead of
> deleting it. Deleting it would lose the management work someone has already done.

**Visibility rule summary.** A risk is visible when its document is visible: its
RLS policy is the same as that for `document_analyses` (`security.document_is_visible`).
This avoids duplicating the sharing model.

**Permissions.** One new permission: `risks.manage`, for those who can change status, assign
an owner, or record a follow-up. **admin** and **analyst** have it. Reading requires no
separate permission: document visibility is sufficient.

**Service, owner, and version** belong to the pentest and are entered when creating the assessment. Versions are sequential when cloning. Cloning rules and potential vulnerability reuse remain open in PP-24.

---

## 7. Main happy path

### 7.1 Summary

1. The user opens `/reports`.
2. The screen displays four indicators:
   - **Open risks**: those that are not closed.
   - **Overdue**: those with a past target date that are not closed.
   - **Pending follow-ups**: those that need follow-up (rule 3).
   - **Current acceptances**: accepted risks with a decision and a date that has not expired (rule 2).
3. Two panels appear below:
   - **Require attention**: the five risks requiring attention, overdue first, then open risks that are not overdue. Each row links to its details.
   - **Portfolio status**: the count for each of the six statuses.
4. All four indicators say “Current status”: they show today's state, not a snapshot.

### 7.2 Risk list

1. The user opens `/risks`; the main list displays **pentests**, not standalone vulnerabilities.
2. Each row identifies the report, service, version, owner, report date (optional), and expiration date (entered manually), respecting document scope and permissions.
3. The user can create a pentest or start one from another; the latter creates the next version without copying vulnerabilities.
4. Each pentest can expand inline to show its vulnerabilities. Selecting a vulnerability opens its management details directly, without requiring the user to enter the pentest and search for it. The links carry `document_id` and `risk_id` and open the pentest and the detail of a vulnerability directly (ADR-72).
5. The **Edit pentest details** action opens a form with service, version, report name, owner name and email, report date, and expiration date. Changing the owner does not change owners already assigned to individual vulnerabilities.
5. The cloned pentest receives the next version, does not carry over vulnerabilities, and is ready to be associated with a new document. The exact metadata to copy is closed in PP-24.

### 7.3 Manage a risk

1. The dialog displays the risk data: **extracted** (title, description, evidence, confidence, and template-defined fields) and **management** (status, owner, target date, decision, notes).
2. Extracted data **cannot be edited**: it is what the engine produced, and engine output is corrected by reanalysis.
3. Management data can be edited:
   - **Status**: one of the six.
   - **Owner**: the email address of the person responsible.
   - **Target date**: the date by which it will be resolved.
   - **Decision**: none, risk acceptance, or remediation.
   - **Notes**: comments and closure validation.
4. If the selected status is `closed` and notes are empty, the backend responds **422**: “Record the closure validation.”
5. If the selected status is `accepted` and the decision or expiration date is missing, the backend responds **422**: “An acceptance requires a type and expiration date.”
6. After saving, the risk has the new status and the change is recorded in history.

### 7.4 Record a follow-up

1. `/follow-ups` lists **pentests** requiring follow-up; it does not list one row per vulnerability.
2. The user opens a pentest and selects one or more of its vulnerabilities requiring follow-up.
3. Clicking **Follow-up** displays the `Follow-up note` field prefilled with an editable template containing the `Follow-up - {report_name}` heading, the ID and name of each selected vulnerability, and a footer with pentest and owner details.
4. Clicking **Preview follow-up email** generates an editable template with the date/author added when saved and the selected vulnerabilities.
5. The user can edit the text and choose **Save without sending** or **Save and send email**. The final edited text is saved; the email receives exactly the same body. A sending failure does not delete the follow-up.
6. External responses are uploaded as PDFs and linked to the entire pentest or a specific vulnerability. Multiple PDFs are allowed at each level; `/follow-ups` displays them with their upload date.
7. The expiration date does not determine an automatic follow-up cadence; the user decides when to record another follow-up.

### 7.5 Review acceptances

1. `/acceptances` contains risks with a recorded decision.
2. As in the prototype, the screen says: “An expired acceptance requires follow-up again.”
3. Each row displays the decision and its expiration date; expired ones are marked.
4. A user with edit permission can attach one or several support PDFs to the accepted vulnerability and open them from the same row. It uses private storage and the per-vulnerability response mechanism already defined; attaching evidence does not change the status or the decision.

### 7.6 Upload a document and associate it with a pentest

1. In the **Upload document** flow, create a pentest or select an existing one before completing the upload.
2. Each PDF report records the service, service version, assessment name, primary owner name/email, official report date (optional), and user-entered expiration date. Whether the latter is required remains pending in PP-26.
3. When analysis finishes, the vulnerabilities found in that document are linked to the selected pentest.
4. The same service can have multiple pentests with different versions and sets of vulnerabilities.
5. Response PDFs can be uploaded from the selected pentest or the relevant vulnerability and are retained in private Storage.

### 7.7 Email template and sending

1. The base follow-up template contains the subject `Follow-up - {report_name}`, a heading, one row per selected vulnerability (`ID - name`), and a footer with pentest and owner details.
2. The prefilled body can be edited before saving; the final body is both the persisted note and the sent email body.
3. The user can save without sending, or enter one or more recipients and explicitly save/send in a single action.
4. Another follow-up can be prepared from a previous history entry. The original append-only entry is not changed; the new content is added as a new record and can be saved without sending or sent.
5. Creating and managing reusable templates is a customer requirement, but editing/permissions and variables remain open in PP-27.

---

## 8. Error paths

| # | Scenario | System behavior | Code |
|---|---|---|---|
| SP-01 | The user **does not have `risks.manage`** | 403. The use case checks permission before reading the row | 403 |
| SP-02 | A risk is **closed** without notes | 422. “Record the closure validation” | 422 |
| SP-03 | A risk is **accepted** without a decision or date | 422. “An acceptance requires a type and expiration date” | 422 |
| SP-04 | The risk **does not exist** or belongs to another document | 404 | 404 |
| SP-05 | The risk **key** already exists in that document | 409. Two risks cannot have the same key | 409 |
| SP-06 | A **follow-up without a note** is recorded | 422. A follow-up without a note is not a follow-up | 422 |
| SP-07 | The status of a **closed** risk is changed | Allowed. The prototype allows this (status is a dropdown), and history records the change | 200 |
| SP-08 | The **current analysis no longer produces** the risk | It appears in the list marked as not detected in the current analysis, with its management data intact | 200 |
| SP-09 | The risk's document is **deleted** | The risk is deleted with it (cascade), as is its history | — |
| SP-10 | Two people change the status **at the same time** | The last write wins. History records **both** changes, with their authors and timestamps | 200 |
| SP-11 | The user **cannot see** the risk's document | 404. Its existence is not confirmed | 404 |
| SP-12 | The decision is a **remediation** | Accepted like an acceptance: the remediation also expires on its date | 200 |

---

## 9. Edge cases and “silly” cases

### Edge cases

| # | Case | System behavior |
|---|---|---|
| EC-01 | The risk **expires** and is then accepted again | The summary counts it as overdue until it is accepted with a new date |
| EC-02 | A risk has a **current acceptance** | It does **not** need follow-up: the current acceptance covers it |
| EC-03 | Analysis is **rerun** and the risk disappears | Its row and management data are retained; the list marks it as not detected |
| EC-04 | Analysis is **rerun** and the risk returns with **different data** | Extracted data is updated; status, owner, and notes are retained |
| EC-05 | A risk has **no target date** | It is never overdue. The summary does not count it as overdue |
| EC-06 | The target date is **today** | It is not overdue yet: the rule is “target date < today” |
| EC-07 | A **closed** risk has notes | It does not appear among open, overdue, or follow-up risks |
| EC-08 | The user records **multiple follow-ups** | All remain in history; no limit or monthly cadence is imposed |
| EC-09 | A document has **200 risks** | The list is paginated. The summary counts the full set, not just the page |
| EC-10 | The organization has **many documents** | Scope is determined by `analyses.view_all`, as with the document list |

### “Silly” cases

| # | Case | System behavior |
|---|---|---|
| CE-01 | The client invents a risk **key** | There is no endpoint for creating risks. Keys are generated by the pipeline |
| CE-02 | The client changes a risk **title** | Not allowed: the title is extracted data. Correct it by reanalysis |
| CE-03 | The client sets an **invented status** | 422: status must be one of the six defined values |
| CE-04 | The client deletes **history** | There is no endpoint. History is append-only |
| CE-05 | The client enters an **uppercase decision** | It is normalized: the decision is one of the three lowercase values |
| CE-06 | The client submits **zero risks** | The analysis is still persisted. There are no risks to manage, and the screen says so |
| CE-07 | The client enters an **owner who is not a user** | Accepted: they may be someone in the organization who does not yet have an account |

---

## 10. Acceptance criteria

### CA-01: A risk is an entity with a lifecycle
**Given** an analyzed document
**When** its risks are queried
**Then** each risk has its own status, owner, target date, and decision
**And** it is not merely a row in the analysis `jsonb`
**PASS** — `backend/tests/integration/test_risks.py::test_risk_management_records_history_and_follow_up`: list and details come from `risks`, not the analysis JSON.

### CA-02: The initial status is open
**Given** a newly extracted risk
**When** it is queried
**Then** its status is `open`
**And** it has no owner, target date, or decision
**PASS** — `backend/tests/integration/test_risks.py::test_risk_management_records_history_and_follow_up` verifies the initial `open` status and default owner.

### CA-03: Closing requires closure validation
**Given** a risk with status `closed` and no notes
**When** it is saved
**Then** the response is 422 and says that closure validation is missing
**And** the previous status remains in effect
**PASS** — `backend/tests/integration/test_risks.py::test_risk_management_records_history_and_follow_up` verifies 422 for invalid closure and acceptance; the risk domain rules are covered in `backend/tests/unit/test_risks.py`.

### CA-04: Acceptance requires a decision and date
**Given** a risk with status `accepted` and no decision or expiration date
**When** it is saved
**Then** the response is 422 and says that the type or date is missing
**PASS** — `backend/tests/integration/test_risks.py::test_risk_management_records_history_and_follow_up` verifies 422 when acceptance data is missing; domain rules are covered in `backend/tests/unit/test_risk_rules.py`.

### CA-05: History only grows
**Given** a risk whose status was changed and for which a follow-up was recorded
**When** its history is queried
**Then** both entries are present, with their authors and dates
**And** there is no way to edit or delete them
**PASS** — `backend/tests/integration/test_risks.py::test_risk_management_records_history_and_follow_up` verifies status, assignment, and follow-up entries with actor/date. The API exposes no edit/delete history operations; migration policies restrict direct writes.

### CA-06: Reanalysis preserves management data
**Given** a risk with status `in_remediation`, an owner, and notes
**When** the document is reanalyzed and the risk returns with different extracted data
**Then** the extracted data is updated
**And** the status, owner, and notes remain unchanged
**PASS** — `backend/tests/integration/test_reanalysis.py::test_reanalysis_updates_findings_and_preserves_management_fields` passed against local Supabase and verifies extracted-data updates, preservation of management fields and identity, and marking of missing findings.

### CA-07: An expired acceptance requires follow-up again
**Given** an accepted risk with a past expiration date
**When** the follow-up inbox is queried
**Then** the risk appears in it
**PASS** — `backend/tests/integration/test_risks.py::test_risk_management_records_history_and_follow_up` verifies an expired acceptance reappears in `/follow-ups`; `backend/tests/unit/test_risk_rules.py` covers the expiration rule.

### CA-08: Follow-ups are recorded per pentest without automatic periodicity
**Given** a pentest with vulnerabilities requiring follow-up
**When** a follow-up including them is recorded
**Then** the pentest follow-up is dated and the selected vulnerabilities are identified in that record
**And** the user can record another follow-up when needed; no recurrence is calculated
**PASS** — `backend/tests/integration/test_risks.py::test_pentest_follow_up_groups_vulnerabilities_and_saves_recipients` verifies selected vulnerabilities and recipients; the implementation has no automatic recurrence.

### CA-09: The summary reports our defined metrics
**Given** a set of risks
**When** the summary is queried
**Then** it returns open risks, overdue risks, pending follow-ups, and current acceptances
**PASS** — `backend/tests/unit/test_risks.py::test_summary_counts_overdue_risks_and_attention_order` and `backend/tests/integration/test_risks.py::test_risk_management_records_history_and_follow_up` verify summary indicators.

### CA-10: Permission is checked in the use case
**Given** a user without `risks.manage`
**When** they change a risk's status through the API
**Then** the operation is denied even if the router allowed it
**PASS** — `backend/tests/integration/test_risks.py::test_user_without_permission_cannot_manage_risks_or_view_another_team` verifies 403; `backend/tests/unit/test_risks.py::test_list_risks_requires_permission_before_querying` verifies permission is checked before querying.

### CA-11: A risk is visible when its document is visible
**Given** a user who cannot see a document
**When** they request its risks
**Then** the response is 404
**PASS** — `backend/tests/integration/test_risks.py::test_user_without_permission_cannot_manage_risks_or_view_another_team` verifies 404 for an invisible risk.

### CA-12: Extracted data is not manually edited
**Given** a risk with a title, evidence, and template fields
**When** its details are queried
**Then** that data is present but cannot be changed through the API
**PASS** — `backend/tests/integration/test_risks.py::test_risk_management_records_history_and_follow_up` submits altered `key`/`title` fields and verifies extracted title and evidence remain unchanged.

### CA-13: The screen follows the prototype's structure
**Given** the user opens `/risks`
**When** the list loads
**Then** they see pentests that can expand inline to show their vulnerabilities
**And** selecting a vulnerability opens its management details directly
**And** they can create a new pentest or create the next version from another pentest, without copying vulnerabilities and with a new analysis associated
**PASS** — `RisksView.vue` groups reports by service/version, expands vulnerabilities inline, and opens a selected vulnerability directly from its `risk_id`; report endpoints support creating and cloning as the next version. Frontend coverage is in `RisksView.spec.ts` and `RiskPortfolioList.spec.ts`.

### CA-14: Out-of-scope data remains excluded
**Given** the management phase
**Then** general and detailed reports can be downloaded as XLSX, JSON, or CSV; they include only vulnerabilities visible to the account, and CSV formulas are neutralized.
**PASS, with transport-level limitation** — `backend/tests/unit/test_risks.py::test_general_report_groups_by_document_and_detailed_report_hides_internal_key`, `test_csv_neutralizes_formula_prefixes`, and `test_generate_report_requires_permission_before_reading` cover report content, permission, and formula neutralization. `test_report_http_response_has_expected_content_type_and_attachment_headers` invokes the route function and verifies the returned response object's XLSX/JSON/CSV media types, non-empty bodies, and attachment filenames. It does not exercise the endpoint through an ASGI/TestClient request.

### CA-15: Associate the uploaded document with a pentest
**Given** a user uploading a document
**When** they enter the required metadata and select the PDF in the report dialog
**Then** the PDF is associated with the assessment and resulting vulnerabilities inherit the primary owner as their initial owner
**PASS** — `NewDocumentView.vue` requests and sends report metadata; the API persists the pentest and findings receive the default owner on creation. See risk and document integration tests.

### CA-16: Attach external responses to a vulnerability
**Given** a pentest vulnerability
**When** an external PDF response is uploaded
**Then** it is stored privately and associated with that vulnerability with its upload date
**And** multiple documents can be associated with one vulnerability
**PASS** — `backend/tests/integration/test_risks.py::test_private_pdf_responses_are_associated_with_vulnerability_and_pentest` uploads a PDF to private Storage, associates it with a vulnerability, and lists it; migration 035 defines private vulnerability response storage.

### CA-19: Attach external responses to a pentest
**Given** a pentest visible to a user with edit permission
**When** they upload an external PDF response to the pentest
**Then** it is stored privately and associated with the pentest with its upload date
**And** multiple documents can be associated with the same pentest
**PASS** — `backend/tests/integration/test_risks.py::test_private_pdf_responses_are_associated_with_vulnerability_and_pentest` uploads, registers, and lists a PDF associated directly with a pentest. All 4 tests in this integration file passed against local Supabase; migration 038 was already applied. No database reset was run.

### CA-20: The report distinguishes identifier, title, and overdue status
**Given** a detailed report with findings both with and without an explicit code
**When** it is exported to XLSX, JSON, or CSV
**Then** `Vulnerability` contains the visible code if provided by the document, `Title` contains the title, and a title is not duplicated as an identifier
**And** `Overdue` is represented as `Yes` or `No`, without Excel-localized booleans
**PASS** — `backend/tests/unit/test_risks.py::test_general_report_groups_by_document_and_detailed_report_hides_internal_key` verifies the visible code, separate title, absence of an invented identifier, English decision, and `No` in `overdue`.

### CA-17: Send the saved follow-up by email
**Given** a saved follow-up for one or more vulnerabilities
**When** the user edits the template, provides recipients, and clicks save/send
**Then** the body prepared from the template is sent and the result is recorded without losing the follow-up on failure
**PARTIAL** — `backend/tests/integration/test_risks.py::test_pentest_follow_up_groups_vulnerabilities_and_saves_recipients` verifies successful delivery, recipients, and persisted `sent` status. The UI supports saving without sending and save/send. No test currently forces email delivery failure and verifies that the saved follow-up remains with a failed status. Custom reusable templates (PP-27) and visual validation with a local provider also remain pending.

### CA-18: Edit pentest metadata
**Given** a pentest visible to a user with `risks.manage`
**When** they update its metadata through the form
**Then** the service, version, name, owner, and dates are saved and reflected in the pentest
**And** individual owners of existing vulnerabilities do not change
**PASS** — the use case validates permission, required fields, and email; the write uses the actor's JWT and RLS. Unit tests and the OpenAPI contract.

### CA-21: Consult and attach acceptance evidence
**Given** an accepted risk visible to the user
**When** they open `/acceptances`
**Then** they see the support PDFs associated with it, with their date, and can open them
**And** a user with `risks.manage` can attach another PDF without leaving the inbox
**PARTIAL** — the upstream frontend test verifies the acceptance PDF, its date, and the upload control in the row ("shows the acceptance PDF and offers to upload evidence without opening the detail"); its English counterpart in `frontend/src/components/RiskPortfolioList.spec.ts` is pending with the frontend upstream delta. The upload and the read use the existing private routes per vulnerability and the RLS of migration 035.

### Personal saved risk views

- Reopen a named view after signing out and signing back in; its report search, finding search,
  and finding status remain available in the grouped `/risks` screen.
- Reopen the view against current findings and permissions. A view stores criteria only, not
  findings, extracted content, or document text. Another user (including an admin) or another
  active organization cannot read or update it.
- Editing filters for the current visit does not change the saved view unless explicitly updated.
  Overdue and assignee filters, sharing, and Home changes are outside this slice.

### HU-13 audit gaps and closure conditions

- **CA-14 transport verification:** response headers and content types are checked on the route's returned `Response`, but no test sends an HTTP request through `TestClient`/ASGI. Add this before claiming full HTTP-level export verification.
- **CA-17 email failure path:** add a test that forces the mail adapter to fail, then verifies the follow-up remains persisted and its email status records failure.
- **Follow-up screen coverage:** there is no `frontend/src/views/FollowUpsView.spec.ts`. Existing component/service tests do not verify the view's history search/status filters, resend/edit actions, or pentest/vulnerability PDF response presentation as a combined flow.
- **Visual verification:** still requires manual browser validation, especially the risk, follow-up, and acceptance workflows.
- **PP-27:** administration of custom reusable email templates remains unresolved and out of implementation scope until the pending decision is closed.
- **CA-21 acceptance evidence:** the English `frontend/src/components/RiskPortfolioList.vue` does not yet render the acceptance PDF or offer the upload control, and the English test does not yet cover it. Both arrive with the frontend upstream delta (T3); the scope row 17 and section 7.5 already state the upstream behavior.

These gaps do not negate the passing criteria above, but HU-13 must remain open until the required automated and manual evidence is supplied and PP-27 is resolved or explicitly excluded from the story's closure scope.

---

## 11. What this story adds to the project

### New functional requirements

Added to section 7.1 of `docs/PRODUCT-CONTEXT.md`:

| RF | Requirement |
|---|---|
| RF-26 | Manage the lifecycle of an extracted vulnerability: status, owner, target date, and acceptance decision |
| RF-27 | Query the vulnerability portfolio grouped by service, version, and report |
| RF-28 | Record pentest follow-ups, with one or more vulnerabilities, in an append-only history |
| RF-29 | Capture report metadata and assign the owner as the initial owner of new findings |
| RF-30 | Optionally email a saved follow-up and support reusable templates |
| RF-31 | Associate multiple response PDFs with a pentest or vulnerability and view them from follow-ups |

### Screens

Added to section 11 (screen map) of `docs/FRONTEND-ARCHITECTURE.md`:

| Route | Screen | Permission |
|---|---|---|
| `/reports` | Risk portfolio summary | `documents.view` |
| `/risks` | Grouped pentests; vulnerabilities shown when one is selected | `documents.view` |
| `/follow-ups` | Pentest follow-ups, vulnerability selection, and PDF responses | `documents.view` |
| `/acceptances` | Risk acceptances and their expiration | `documents.view` |

### Design-system components used

HU-13 uses the shared `DataTable`, `TableColumn`, `Toolbar`, `Pagination`, and `MetricCard`
components. They are implemented under `frontend/src/components/`; keep the story screens
consistent with the shared design system rather than adding one-off equivalents.

### Endpoints

| Method | Route | Description |
|---|---|---|
| GET | `/api/v1/risks` | Lists visible risks, with search, status filtering, and pagination |
| GET | `/api/v1/risks/summary` | The four indicators, items requiring attention, and portfolio status |
| GET | `/api/v1/risks/follow-ups` | Risks requiring follow-up |
| GET | `/api/v1/risks/acceptances` | Risks with a recorded decision |
| GET | `/api/v1/risks/reports` | Downloads a general or detailed report as XLSX, JSON, or CSV |
| GET | `/api/v1/risks/{risk_id}` | Risk details, with history |
| PUT | `/api/v1/risks/{risk_id}` | Changes status, owner, date, decision, and notes |
| POST | `/api/v1/risks/{risk_id}/follow-ups` | Records a risk follow-up |
| GET / POST | `/api/v1/risks/follow-ups/pentest` | Lists or records pentest follow-ups |
| PUT | `/api/v1/risks/pentest/{document_id}` | Updates pentest metadata |
| GET / POST | `/api/v1/risks/{risk_id}/responses` | Lists or registers vulnerability response PDFs |
| GET | `/api/v1/risks/pentest/{document_id}/responses` | Lists vulnerability responses for a pentest |
| GET / POST | `/api/v1/risks/pentest/{document_id}/response-files` | Lists or registers pentest response PDFs |

> **Route order matters.** Declare `/summary`, `/follow-ups`, `/acceptances`, and `/saved-views`
> **before** `/{id}`; otherwise, the `id` route captures them.

### Personal saved risk views API (ADR-95)

All operations use the current user's bearer JWT, `documents.view`, and current organization
membership. There is no owner or organization parameter.

| Method and path | Request | Success |
|---|---|---|
| `GET /api/v1/risks/saved-views` | No body; optional `page` (default 1, minimum 1) and `size` (default 20, 1–100) | `200`; `data` is an array ordered by name then UUID, empty if none. The envelope also contains `page`, `size`, `total`, `totalPages`, `hasNext`, and `hasPrevious`. |
| `POST /api/v1/risks/saved-views` | Full body below | `201`; `data` is the new view. Duplicate names are allowed; this never overwrites an existing ID. |
| `PUT /api/v1/risks/saved-views/{view_id}` | UUID path parameter and full body below | `200`; `data` is the updated view with the same ID. A missing or out-of-scope ID returns `404` (`not_found`, `Saved risk view not found`). |

Write body (all fields required; unknown fields rejected at both levels):

```json
{
  "name": "Gateway review",
  "filters": {
    "report_search": "Gateway",
    "finding_search": "TLS",
    "finding_status": "open"
  }
}
```

The API trims the name and requires 1–120 characters. Each search is a string of 0–256
characters saved as supplied; use an empty string for no search. Strings cannot contain a
null character. Finding status is one of `open`, `in_remediation`, `pending_retest`,
`pending_validation`, `accepted`, or `closed`, or `null` for all statuses. Each returned view
is exactly the body shape plus an `id` UUID at the top level of that view. The standard
success envelope is `{"success":true,"message":"OK","data":...,"errors":null,"timestamp":"<RFC 3339 UTC>"}`.
Missing or invalid sessions return `401` (`unauthenticated`); missing permission or membership
returns `403` (`forbidden`), and a session without a profile returns `403` (`profile_not_found`).
Invalid bodies, path values, or pagination return `422` (`request_validation_error`) with
`data: null` and `errors: [{code, detail}]`.

T3 should apply the returned criteria through the existing grouped screen without calling a
new findings endpoint or saving on filter changes. There is no delete or sharing endpoint.

### Implementation decisions (and where they are recorded)

1. **Migration.** This story's migration is **031**: 027 belongs to HU-10, 029 to HU-11, and
   030 to HU-12 (deletion). Numbers cannot overlap: the Supabase CLI tracks migrations by
   numeric prefix, and if two migrations share a number, the second is silently skipped.
2. **ADRs.** This story's ADRs start at **54**: 48 and 49 belong to HU-10, and 50 through 53
   belong to HU-11. The free numbers (48–49 and 50–53) will be filled when those branches merge.
3. **PP-15 closes with this story** (the result has a lifecycle). **PP-13 remains open**:
   the customer decides which fields the template defines, and this story does not set them.

---

## 12. Source of each decision

| Decision | Source |
|---|---|
| The six statuses | The prototype (`vulnerability-tracker`, `public/index.html`), using its own names |
| The three rules (overdue, current acceptance, needs follow-up) | The prototype, which defines them because the domain requires them |
| Closing requires a note; acceptance requires a decision and date | The prototype and its messages |
| Append-only history | The prototype and the project's `job_activities` |
| The edit dialog | The prototype |
| The structure of the four screens | The prototype |
| Risks are created by analysis, not manually | Decision in this story: a risk that did not come from analysis is not a risk |
| Extracted data is not manually edited | Decision in this story: correct it by reanalysis (HU-10) |
| Follow-up email is optional and sent after saving | Customer's updated context; provider and template administration remain open |
| Severity is not a fixed column | PP-13 remains open: the customer defines it in the template |
| Risks are not deleted | Decision in this story: deletion desynchronizes evidence management |
