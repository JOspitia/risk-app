# User Stories — Risk-app

> Project user stories. Each describes **a user goal**, the happy path, error paths, and
> verifiable **acceptance criteria**.
>
> They do not duplicate the technical specification: that lives in [`../ARCHITECTURE.md`](../ARCHITECTURE.md)
> (34 ADRs) and [`../../SKILL.md`](../../SKILL.md) (the 9 code contracts). This document covers
> **user value** and **how readiness is verified**.

- **Status:** current
- **Last updated:** 2026-11-27
- **Format:** adapted from earlier project documentation and `Serviklapp/docs/hus/`, then unified
  in the 10-section outline already used by both projects.

---

## 1. What a user story contributes here—and what it does not

| Already exists | What the user story contributes |
|---|---|
| Functional requirements (RF-01 to RF-25) in `PRODUCT-CONTEXT.md` | The user **journey**, not a list of capabilities |
| 34 ADRs explaining each technical decision | **Error paths**: what happens when something fails |
| The 9 code contracts in `SKILL.md` | **Acceptance criteria** in PASS / FAIL format |
| 17 verification gates in `CHECKLIST.md` | **Scope**: what is explicitly out of scope |

**Rule:** a user story does not introduce business data that does not exist. If a field or
rule has not been decided, mark it `[PENDING]` and record it in `PENDING-DECISIONS.md`.
Do not fill it with a plausible example.

---

## 2. Shared outline

All user stories use the same 10 sections, in this order:

1. **Title and description** — the user's goal, in one sentence.
2. **Scope and out of scope** — what this story does and what the next one does.
3. **Blockers and dependencies** — what must exist first and what this story depends on.
4. **Variables and configuration** — parameters and their default values.
5. **Assumptions** — what is taken as true until proven otherwise.
6. **Data model** — only if the story creates or changes tables.
7. **Main happy path** — numbered, step by step.
8. **Error paths** — expected errors, with their code and message.
9. **Edge cases and "stupid" cases** — boundaries and abuse cases.
10. **Acceptance criteria** — Given / When / Then, each PASS / FAIL.

---

## 3. Story index

| HU | Title | Covers | Status |
|---|---|---|---|
| [HU-01](HU-01-ACCESS-AND-SESSION.md) | Sign-in and session | RF-01, ADR-05 | Written |
| [HU-02](HU-02-ROLES-AND-PERMISSIONS.md) | Roles and permissions | RF-15, ADR-12, ADR-17 | Written |
| [HU-03](HU-03-USER-ADMINISTRATION.md) | User administration | RF-16, ADR-13, ADR-18 | Written |
| [HU-04](HU-04-ENGINE-CONFIGURATION.md) | AI engine configuration | RF-02, RF-20, ADR-16 | Written |
| [HU-05](HU-05-MODEL-COMPATIBILITY-AND-DOWNLOAD.md) | Device compatibility and model download | RF-13, ADR-06, ADR-19 | Written |
| [HU-06](HU-06-UPLOAD-AND-ARCHIVING.md) | Document upload and archiving | RF-03, RF-22, ADR-20 | Written |
| [HU-07](HU-07-DOCUMENT-ANALYSIS.md) | Document analysis (ETL + Map-Reduce) | RF-04 to RF-07, ADR-08, ADR-09, ADR-11 | Written |
| [HU-07 GUIDE](HU-07-MANUAL-VERIFICATION.md) | How to verify the analysis manually, step by step | - | Guide |
| [HU-08](HU-08-JOB-TRACKING.md) | Job tracking | RF-17, RF-18, RF-21, ADR-14 | Written |
| [HU-09](HU-09-RESULTS-CONSULTATION.md) | View and download results | RF-09, RF-19, RF-23, ADR-15 | Written |
| [HU-10](HU-10-REANALYSIS-WITH-CURRENT-TEMPLATE.md) | Reanalyze with the current template | RF-24, DP-13, ADR-20 | Written |
| [HU-11](HU-11-EXTRACTION-TEMPLATES.md) | Extraction templates | RF-11, ADR-34 | Written |
| [HU-12](HU-12-DOCUMENT-DELETION.md) | Delete a document and its archive | RF-25, ADR-20, ADR-22 | Written |
| [HU-13](HU-13-RISK-MANAGEMENT.md) | Manage extracted risks (lifecycle) | RF-26 to RF-28, PP-15 | Written |

### 3.1 Implementation order

The user stories are not all independent. This is the order in which they can be built:

```
HU-01 (session)
   |
   +-> HU-02 (permissions) -> HU-03 (user administration)
   |                                |
   +-> HU-04 (engine) -------- HU-05 (compatibility)
   |                                |
   +-> HU-06 (upload) ---------> HU-07 (analysis) --> HU-08 (tracking)
   |                                                              |
   +--------------------------------------------------------------+--> HU-09 (view results)
   |                                                                      |
   +-> HU-11 (templates) ----> HU-12 (deletion)                           |
   |                                                                      |
   +----------------------------------------------------------------------+--> HU-10 (reanalyze)
   |                                                                      |
   +-> HU-09 (view results) --> HU-13 (risk management)
```

**HU-01 is the only blocker for all other stories.** The others can be built in any order
once their blockers are resolved.

**In practice, HU-11 (templates) comes before HU-07 (analysis)**, although it is not a
formal blocker: analysis needs a template to extract from, and the v1 seed template is
provided by the migration. HU-07 is blocked by the seed's existence, not by completion of
the story.

**HU-12 (deletion) comes last**: it requires the archived file provided by HU-06.

**HU-13 (risk management) is the next phase**: it requires risks from HU-07 and result
viewing from HU-09. It closes **PP-15**, which was open under the assumption that results
were read-only until resolved.

---

## 4. How to use a user story in day-to-day work

- **During implementation:** the story defines the expected behavior. Acceptance criteria
  translate **directly into tests**. If a criterion has no test, the story is not done.
- **During review:** go through the acceptance criteria and mark PASS / FAIL. A FAIL means
  the story is not ready.
- **During the demo:** each story's happy path forms part of the script. If a story is
  missing, the demo loses a step.
- **When integrating the frontend:** Gate 9 in `CHECKLIST.md` (frontend ready) verifies
  that the API meets the promises made by the user stories.

### 4.1 User stories guide; the checklist verifies

This is the question most often repeated when resuming the project: **follow the story or
the gate?**

**User stories guide the work.** They are the unit of work: each describes user behavior,
with its happy path, error paths, and acceptance criteria. Implement **one story**, not
"one gate."

**The checklist verifies.** Gates are not a task list: they are **conditions that must be
met** for the implementation to be correct. A gate is not "implemented"; it is **checked**
when supporting code exists and has been verified.

> A gate is not a task. It is a property the code either has or does not have.

### 4.2 The cycle

```
1. Choose the next story (using the dependency graph in section 3).
2. Implement its behavior and tests.
3. Verify the gates touched by that story -> mark [x] with evidence.
4. The story is done when its acceptance criteria PASS.
```

Step 3 connects the two: **completing a story activates the checklist items it covers**,
not the other way around.

### 4.3 Where to find the "which gate maps to which story" table

In [CHECKLIST.md](../../CHECKLIST.md), section **"Gates by user story."** It is the only
place showing which checklist items are activated when each story is completed.
---

## 5. Traceability

Each story states which **FR** (functional requirement) and **ADR** (technical decision) it
covers. If a code change invalidates a story, update both in the same commit.

The complete FR index is in [`../PRODUCT-CONTEXT.md`](../PRODUCT-CONTEXT.md#71-functional), and the ADR
index is in [`../ARCHITECTURE.md`](../ARCHITECTURE.md#10-architecture-decision-records-adrs).
