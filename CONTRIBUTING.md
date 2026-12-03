# Commit and Pull Request Guide

> How to write commit messages and pull requests for this repository.
> **The convention is part of the project**: it applies from the first commit.

- **Status:** Current
- **Last updated:** 2026-11-27

---

## 1. Why a Convention

The repository history is documentation. A well-written commit message answers
three questions without opening the diff:

1. **What** changed.
2. **Why** it changed (the reason cannot be inferred from the diff).
3. **How** it is verified.

The repository already records those facts in ADRs and user stories. The commit
provides the **summary and traceability** layer that connects them.

---

## 2. Commit Format

Use **Conventional Commits**, with English types and descriptions.

```
<type>(<scope>): <description>

<body: what and why>

<footer: references>
```

### 2.1 Types

| Type | When |
|---|---|
| `feat` | New user-facing capability |
| `fix` | Fix a defect |
| `docs` | Documentation: `.md`, ADRs, user stories, diagrams |
| `refactor` | Restructuring **without** behavior changes |
| `test` | New or updated tests |
| `perf` | Performance improvement |
| `build` | Dependencies, `pyproject.toml`, `Dockerfile`, CI |
| `chore` | Tasks that do not change code or docs (formatting, `.gitignore`) |
| `revert` | Revert a previous commit |
| `ci` | Continuous integration configuration |

### 2.2 Scope

Optional. The affected module, in lowercase with no spaces:

```
auth, permissions, pipeline, storage, llm, frontend, migrations, docs, infra
```

### 2.3 Description

- **Imperative:** "add," not "added" or "adds."
- **In English, without unnecessary jargon.**
- **No final period.**
- **Concise:** 72 characters maximum. If it does not fit, put the detail in the body.
- **Include context in the first line:** "add" alone says nothing. "add schema
  validation to LLM output" does.

### 2.4 Body

Use the body when the first line does not explain **why**. Wrap at 72 characters.

```
docs: add document analysis user story

The user story defines the Map-Reduce flow and the explicit error when a PDF has
no text layer. Without it, that failure could appear as an empty analysis marked
complete.

Closes HU-07.
```

### 2.5 Footer

```
Refs: HU-07
Closes: ADR-11
```

Reference the ADR or user story implemented by the commit. This makes it possible
to trace why each line of code exists.

---

## 3. Examples

```
docs: add initial Risk-app documentation structure
docs: add roles and permissions user story
feat(auth): validate the Supabase JWT on every request
fix(permissions): deny by default when permission is absent from the matrix
refactor(chunking): derive chunk size from the model context window
test(documents): cover the full lifecycle against real Supabase
build: pin Python 3.14.10 and FastAPI 0.165.0
chore: exclude generated documentation from version control
```

---

## 4. Commit Rules

1. **One commit, one objective.** If the message needs "and," it probably describes two
   commits.
2. **A commit must not break the build.** If a commit leaves the suite failing, the history
   lies about the project's state.
3. **Do not rewrite published history.** If a change has already been pushed, fix it with a
   new commit, not a rebase.
4. **The body explains why.** The *what* is already in the diff.
5. **Commit early and often.** Create one commit per completed logical unit.
6. **No secrets.** No keys, `.env` files, or tokens. `.gitignore` excludes them, but the
   committer remains responsible.

---

## 5. Branches

| Branch | Use |
|---|---|
| `main` | Stable branch; deployed code |
| `feat/<description>` | New capability |
| `fix/<description>` | Defect fix |
| `docs/<description>` | Documentation |
| `refactor/<description>` | Restructuring |

**Rule:** `main` only receives changes that pass the `CHECKLIST.md` gates. Work
happens on a branch and reaches `main` through a pull request.

### 5.1 The Branch Names the User Story It Closes

The branch is the delivery unit, and the **user story** is the deliverable. Therefore,
the branch name includes the user story number:

```
feat/hu-01-session
feat/hu-02-permissions
feat/hu-06-document-upload
```

This convention answers at a glance: **which gates this branch activates**. The full
map is in the "Gates by User Story" section of `CHECKLIST.md`.

### 5.2 Naming

| Branch purpose | Name | Example |
|---|---|---|
| Closes a user story | `feat/hu-<NN>-<purpose>` | `feat/hu-06-document-upload` |
| Closes a user story and fixes an issue | `fix/hu-<NN>-<purpose>` | `fix/hu-09-paginated-results` |
| A work block that is **not** a user story | `feat/<block>-<purpose>` | `feat/schema-rls-migration` |
| Documentation only | `docs/<subject>` | `docs/analysis-result-contract` |

The third case exists because some work does not close a user story. Migrations,
skeletons, and contracts are **work blocks**, named for what they do.

> **The user story number is what makes this convention useful.** Without it, a branch
> says which *area* it touches (`cli-supabase-back`) but not what it **closes**. With it,
> the pull request, user story, and checklist items are linked.

### 5.3 One Branch per User Story, Not per Layer

The backend and frontend work for a user story belong **on the same branch** and in the
same pull request.

The workflow determines this: a user story closes when its acceptance criteria pass
and its checklist items are marked with evidence. If backend and frontend work are
separated, the story remains open across two pull requests, leaving an intermediate
state where it is only half complete.

Each user-story pull request also includes the checklist items it activates, marked
with verification evidence.

---

## 6. Pull Requests

### 6.1 Title

Use **the same format as a commit**. The pull request title summarizes the branch;
a title such as "miscellaneous changes" is not reviewable.

```
feat(pipeline): add browser-based Map-Reduce analysis
```

### 6.2 Body

Use five sections, in this order:

```markdown
## What

One or two sentences describing what the pull request does.

## Why

The problem it solves. Cite the relevant ADR or user story, if any.

## Validation

State what was run and the result. Explicitly say if tests were not run.

## Traceability

- RF: RF-04, RF-05, RF-06
- ADR: ADR-08, ADR-09
- HU: HU-07

## Checklist

- [ ] The use case returns a DTO, not a raw entity
- [ ] LLM output is validated against the schema before persistence
- [ ] Lifecycle tests pass against real Supabase
```

### 6.3 Before Requesting Review

- [ ] The branch is up to date with `main`.
- [ ] The applicable `CHECKLIST.md` gates pass.
- [ ] The affected user story's acceptance criteria have tests.
- [ ] The pull request explains **why**, not only **what**.
- [ ] No secrets, `.env` files, or real customer data are included.

### 6.4 Merging

- Use squash when the branch contains exploratory commits that do not belong in the
  project history.
- Use a merge commit when every commit is meaningful on its own. **This repository uses
  the latter**: every commit in the history must explain something.

---

## 7. What Does NOT Belong in a Commit

| Excluded item | Why | Where it belongs |
|---|---|---|
| Keys, tokens, `.env` files | They leak, and repository history cannot be truly cleaned | Provider environment variables |
| Generated files (`dist/`, `__pycache__/`) | Diff noise | Regenerate them |
| Formatting mixed with logic changes | Obscures the meaningful diff | Separate commits |
| Hand-written files over 500 lines | They are not reviewable | Generate them from a template |
| Customer document text | It is the project's most sensitive asset | Private storage with RLS |

---

## 8. References

| Document | Contents |
|---|---|
| [`AGENTS.md`](AGENTS.md) | Repository rules and required reading order |
| [`CHECKLIST.md`](CHECKLIST.md) | Gates to pass before merging |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | ADR index |
| [`docs/HU/INDEX.md`](docs/HU/INDEX.md) | User stories and their traceability |
