Feature: HU-05 compatibility checks and local model download.
Implementation branch: `feat/hu-05-model-compatibility-download` | Tracker branch: `feat/hu-05-chain` | Delivery: feature-branch-chain (user-selected 2026-11-29) | Runner: `frontend/` npm scripts.

## Specs

### S1 — Resume HU-05
User request (translated): “These changes were made on a branch; can you continue the work on the previous branch? I was using MiniMax AI for that process and am now using GPT-6 Luna, so you’ll need context. I’m using Engram, or you can follow the documents in the docs folder.”

Implement and verify the acceptance criteria and error paths in `docs/HU/HU-05-MODEL-COMPATIBILITY-AND-DOWNLOAD.md`. Exact requirements relevant to the resumed blockers:

> `MAX_MODEL_SIZE_MB` | `3072` | Above the 3 GB limit
>
> | EC-03 | The user opens the app in two tabs at once | Both detect the cache. If one is downloading, the other waits. WebLLM does not support two engines on the same origin at once |
>
> | SP-04 | The download **exceeds the timeout** (10 min) | It is canceled with a clear message |
>
> | SP-06 | There is not enough disk space | Detect this from the download error. The message states how much is needed and how much is available |
>
> | EC-01 | The device reports 0 MB of VRAM | Treat it as “unknown VRAM”: do not block; suggest the smallest model |
>
> ### CA-11: Local analysis works offline
> **Given** a device with the model already downloaded and no network connection
> **When** the user analyzes a document
> **Then** extraction and analysis complete
> **And** the results are queued for delivery to the server when connectivity returns
> **And** the queue is in **IndexedDB**, not `localStorage`: 50 chunks with summaries and structured data exceed `localStorage` limits
> **And** the queue survives closing the tab

User decision: “Strict cap (Recommended)” for the 3072 MB maximum, despite HU-04's Qwen3 4B catalog entry at 3400 MB. Align selection and download eligibility with that limit.

## Tasks

- T1 | S1 | inline | done; commit `1959d47` (initial HU-05 download flow and tests).
- T2 | S1 | inline | done; implementation, tests, independent recheck, and native review passed; commit `f584ce0`.
- T3 | S1 | inline | done; actual Qwen3 0.6B download in Brave and reuse after returning to the same origin (`127.0.0.1`) manually confirmed.
- T4 | S1 | inline | pending dependency: CA-11's analysis pipeline and IndexedDB result queue belong to HU-07, which is not implemented yet.
- T5 | S1 | inline | in progress; `feat/hu-05-chain` tracker worktree is created from `main`. The implementation diff still needs cohesive <=400-line slices. GitHub PR creation/push/merge is separately blocked until the credential/session is explicitly authorized.

## Log

### L1 — Original request
“Instead of continuing the activity that was underway to implement the HUs and validate the frontend, the work should continue on HU-04/HU-05. The solution was implemented on a new branch based on main, following the repository standard (`CONTRIBUTING.md`, `AGENTS.md`, and `docs/FRONTEND-ARCHITECTURE.md`).”

### L2 — Evidence and decisions
- Resumed saved HU-05 work on `feat/hu-05-model-compatibility-and-model-download`; retained both the original HU-05 WIP stash and the unrelated untracked navigation placeholder in separate stashes.
- Initial verification exposed a progress test that completed its mocked download before rendering progress. The test now holds the engine promise open, and the success state closes the stale confirmation dialog.
- Commit `1959d47`; typecheck, all 120 frontend tests, lint, and build passed; design checker reviewed 71 files with no violations.
- Independent verification found timeout/retry and cross-tab races, missing available-space figure, zero-VRAM suggestion gap, and CA-11 dependency on HU-07.
- The user chose a strict 3072 MB cap. Native review assessment for commit `1959d47` was medium / `under_budget`; no native review was due.
- T2 fixes: WebLLM now runs in a dedicated terminable worker under an origin-wide exclusive Web Lock; timeout cleanup completes before releasing the lock, then retries are bounded. Quota errors include browser-reported free space when available. Zero VRAM is treated as unknown and recommends the smallest eligible model; models above 3072 MB cannot be newly selected, saved, or downloaded, while an existing oversized setting remains visible and can be replaced.
- T2 verification: focused tests passed (5 files / 25 tests); `npm run typecheck`, full `npm run test` (29 files / 128 tests), `npm run lint`, and `npm run build` passed. Design checker reviewed 74 files without violations. Independent verifier recheck passed all five original blockers; its isolated probe passed (1 file / 2 tests). Real browser/WebGPU validation remains pending; no model weights were downloaded.
- Native review for the combined `main..f584ce0` candidate was granted, approved, and acknowledged; lineage `review-a297025c6919d5a7` is burned. One non-blocking readability suggestion noted the duplicated WebGPU documentation URL; it is informational and was not changed in this candidate.

### L3 — Manual download and clearer notice (2026-11-29)
User correction (translated): “Okay, then do that and change the message to make this clear to the user. The message ‘The browser cannot save the model permanently. It was downloaded anyway, but it will have to be downloaded again next session’ is very ambiguous and does not explain it correctly. Was testing only the download enough, or was there something else to test manually?”
- The UI reached “Ready” after download, but Brave did not confirm `navigator.storage.persist()`. This does not prove that the cache will be deleted next session; reopening must be validated in the same browser, profile, and origin.
- The notice was corrected to explain that the model was downloaded, can be reused while it remains cached, and may be removed by the browser under storage pressure or when site data is cleared.
- Focused test `npm run test -- src/components/ModeloEnElEquipo.spec.ts`: 6 passed. The frontend Docker build completed and the local container was recreated; manual download and reopening-cycle confirmation remain pending.

### L4 — Cache confirmation by origin (2026-11-29)
User report (translated): “It was my mistake; it does show as downloaded.”
- The console showed origin `http://localhost:5173`, while the original download used `http://127.0.0.1:5173`; these are different origins and do not share the Cache API.
- Returning to the download origin (`127.0.0.1`), the UI showed the model as downloaded. CA-07 and manual download/cache validation are confirmed. `persistent: false` did not cause this difference.

### L5 — Authorized publishing strategy (2026-11-29)
User decision (translated): “Use a PR chain; don’t ask again. Remember I won’t be around. Always continue using what you recommend.”
- Feature Branch Chain was selected: a tracker draft/no-merge branch from `main`, followed by dependent child PRs; merge the tracker only after the entire chain is integrated.
- `main` is an ancestor of the HU-05 branch. Verified diff: 23 files, 2,656 additions, and 41 deletions (2,697 lines, including the ODD document); strategy and slices follow `skills/chained-pr` and `work-unit-commits`.
- RDD review of range `f584ce0..1a1eb4e` was medium / `under_budget`; native review is not due for this change.
- Local `feat/hu-05-chain` was created for the tracker; the HU-05 worktree remains separate and unchanged by unrelated work.
- Initial mapping confirmed inherited commits are not reviewable PR slices: `1959d47` changes 2,161 lines and `f584ce0` 681; split once by behavior units, keeping tests with code.
