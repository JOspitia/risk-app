Feature: Publish and integrate the side navigation and local CORS settings.
Branch chain: `feat/navigation-layout-cors-01` → `-02` → `-03` | Delivery: stacked PRs to main.
Runners: frontend (`npm run test`, `npm run typecheck`, `npm run lint`, `npm run build`); backend (`uv run pytest -m unit`).

## Specs

### S1 — Publish and integrate the existing changes
User request (translated): “Push those changes. I think there is already a PR; if not, create one and merge it, then update main. Resolve any conflicts, and then I’ll validate everything on the updated HU-05 branch.”

- Check whether a PR already exists for `feat/layout-navigation-and-cors`; if not, publish the slices and create PRs.
- Merge the slices in order only when repository gates allow it; resolve conflicts without overwriting others’ changes.
- After integrating the change, update `main` and `feat/hu-05-model-compatibility-and-model-download`, then verify HU-05 integration.
- Do not force-push or bypass protections.

### S2 — Keep slices reviewable
- The user-selected strategy is “Stacked PRs to main.”
- Each PR must have 400 or fewer changed lines, include its context/dependencies, and keep tests and documentation with the behavior they verify.
- Planned order: local CORS; `AppShell` component and tests; shell integration and documentation.

## Tasks

- T1 | S1-S2 | inline | done; PRs #27–#29 published, each slice under 400 lines.
- T2 | S1-S2 | inline | done; PRs #27–#29 merged; local `main` at `cd6b7bf`; HU-05 integrated locally at `b5fd0b8`.
- T3 | S1 | inline | done; local frontend rebuilt and ready for the user’s manual validation; no model weights were downloaded.

## Log

### L1 — Original request
“Push those changes. I think there is already a PR; if not, create one and merge it, then update main. Resolve any conflicts, and then I’ll validate everything on the updated HU-05 branch.”

### L2 — Evidence and decisions
- `gh pr list` found no existing PR for `feat/layout-navigation-and-cors`; `gh auth status` confirmed the authorized `JOspitia` session, and `git fetch origin main` left `origin/main` at `56f948c`.
- The original diff had 691 changed lines. Final slices: CORS, tests, and tracking note 109; `AppShell.vue` + `AppShell.spec.ts` 391; integration in `App.vue`/`InicioView.vue` + report 286. Order: CORS → shell → integration.
- The selected strategy was “Stacked PRs to main.” RDD is enabled by default; assess each commit with the native command before creating its PR.
- Independent verification recommended covering the actual preflight. The new test fails against the base `main` configuration (1 failure: `127.0.0.1:5173`, HTTP 400) and passes with the change (3 tests); the backend suite had 192 passed, 83 deselected.

### L3 — Publishing and user correction (2026-11-29)
User correction (translated): “What is still pending to do what I asked? Could you just do it and skip the review—just get the change from that branch into main and update HU-05?”
- PR #27 (`fix(cors): allows loopback origin in local development`) was merged with merge commit `90273607e8eb3f993917b763619ef999205fe213`; local `main` fast-forwarded to `9027360`.
- PR #28 (`AppShell` + tests), 391 lines, is open against `main`; PR #29 (integration + report), 286 lines, is open against PR #28. Both report `MERGEABLE`, `CLEAN`, with no remote checks configured in the query.
- The user asked to skip the additional review; the native review of the updated CORS candidate was declined for that candidate only. Previously observed local functional tests remain as evidence.
- PRs #28 and #29: frontend tests (107), lint, typecheck, design checker, and build passed. Focused integration tests on PR #29 passed (10).

### L4 — HU-05 integration and closure (2026-11-29)
User preference (translated): “You’re running all the tests too often, which makes implementation slow. Do that only for major changes, such as implementing a new HU.”
- PR #28 was merged as `fad48d114c9192d478207b74b06d90ea090e1d7d`; PR #29 as `cd6b7bfc364b9417f923c3569bd0c365bd69cf35`. Local `main` ended at `cd6b7bf`.
- `main` was integrated into `feat/hu-05-model-compatibility-and-model-download` with merge commit `b5fd0b8`. Conflicts in `App.vue` and `HomeView.vue` were resolved while preserving HU-05 capability checks, `AppShell`, and module links.
- After resolving conflicts: 13 focused tests passed; frontend suite 133 passed; lint and build passed; design checker reported no violations in 76 files. The build reports a warning about chunks larger than 500 kB but completes successfully.
- The local `frontend-prod` container was rebuilt; the bundle serves `AppShell` and the home view, and the API preflight from `127.0.0.1:5173` returns HTTP 200. The user’s manual validation is ready at `http://127.0.0.1:5173/login`; no model weights were downloaded and HU-05 was not pushed.
- Project testing preference: run the full suite for major changes (for example, a new HU); for small changes, run focused tests only and do not repeat suites without new changes.
