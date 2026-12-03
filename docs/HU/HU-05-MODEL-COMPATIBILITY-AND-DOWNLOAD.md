# HU-05 — Device Compatibility and Model Download

## Header

- **HU ID:** `HU-05`
- **Date:** 2026-11-27
- **Status:** Complete; acceptance criteria verified on 2026-12-02.
- **Covers:** RF-13 (detect device capability and explain when browser mode is not viable), RF-14 (partial: the alternative path does not exist in v1)
- **Related ADRs:** ADR-06 (LLM in the browser), ADR-19 (no hosted mode in v1), ADR-08 (derived chunk size)
- **Blocks:** HU-07 (analysis)
- **Blocked by:** HU-04 (engine configuration)

---

## 1. Title and description

**Title:** HU-05 — Device Compatibility and Model Download

**Description:** Allow anyone to use the application **without installing anything**, and
let them know in advance whether their device can handle the work.

This story has two sides. The first is the **capability check**: when the user enters, the
application checks whether the browser supports WebGPU, how much GPU memory is available,
and whether the selected model fits. If it does not fit, the user finds out **before**
choosing a file, not after waiting for a 3 GB download.

The second is the **model download**: the first time, the browser downloads the weights
(1.5 to 3 GB) and stores them in Cache API. From then on, the application works offline
and at no cost to the project.

**The target user is administrative staff.** The download must therefore be explained in
plain language, not jargon: say how long it will take, explain that it happens only once,
and ask permission explicitly.

---

## 2. Scope and out of scope

### In scope

| # | Capability |
|---|---|
| 1 | Detect WebGPU support, GPU memory, and persistent storage availability |
| 2 | Show a clear notice, with the reason and solution, when the device is unsuitable |
| 3 | Request explicit consent before downloading the model |
| 4 | Download the model with visible progress |
| 5 | Request persistent browser storage and persist the model in the Cache API |
| 6 | Reuse the already-downloaded model on subsequent visits |
| 7 | Allow the model to be deleted from the device |
| 8 | Suggest a model based on detected capability |
| 9 | Prepare a connected document for offline analysis: save the PDF, template, and configuration locally |
| 10 | Persist pending results in IndexedDB and resend them when connectivity is restored |
| 11 | Keep the application shell available through the browser cache so the prepared route can open offline |

### Out of scope

| # | Out of scope | Goes in |
|---|---|---|
| 1 | A server mode for users without WebGPU | Out of v1 (DP-11) |
| 2 | Installing the model outside the browser | Not applicable: users are administrative staff |
| 3 | Download quotas or limits | `[PENDING]` |
| 4 | Sharing the model among users of the same device | `[PENDING]` The cache is browser-specific |
| 5 | Running the analysis | HU-07 |
| 6 | Offline analysis with remote engines | Not applicable: offline preparation only supports local engines |

---

## 3. Blockers and dependencies

### What BLOCKS this HU

- **HU-04**: the configuration specifies which model is downloaded.

### This HU BLOCKS

- **HU-07**: without a model in the browser, there is no analysis.

---

## 4. Variables and configuration

| Parameter | Default | Note |
|---|---|---|
| `MAX_MODEL_SIZE_MB` | `3072` | Above the 3 GB limit |
| `MARGEN_DEL_EQUIPO` | `0.75` | Suggested models use at most 75% of estimated device memory |
| `DOWNLOAD_TIMEOUT_MS` | `600000` | 10 minutes; cancel and retry when exceeded |
| `DOWNLOAD_RETRIES` | `2` | Bounded retry count after network failures |

There is no minimum-VRAM setting. Capability detection estimates available GPU memory as
75% of reported system memory when the browser exposes it; this is a heuristic.

---

## 5. Assumptions

1. WebGPU detection uses `navigator.gpu`. Its absence means **there is no local execution
   in that browser**.
2. VRAM **cannot be queried reliably** from the browser. The estimate is approximate: it
   must be treated as a suggestion, not as a fact.
3. `navigator.storage.persist()` requires user interaction. Consent is therefore requested
   through a button, not when the page loads.
4. Model weights are stored in the **Cache API**. **Not in cookies**: cookies
   have a 4 KB limit.
5. The model is stored **in that user's browser**. It is not shared across devices or
   machines.
6. The download happens **only once**. After that, the model is available offline.
7. If the browser does not support `shader-f16`, some models will not work. The UI warns
   about this instead of failing during download.
8. Capability detection runs **when entering the application**, not when selecting the
   file: the user must know in advance.
9. A device without WebGPU **is outside the v1 product**. The application says so clearly
   and suggests Chrome or Edge. There is no alternative mode (DP-11).
10. To analyze offline, the user opens the document while connected and clicks
    **Prepare for offline use**. The browser retains the PDF, selected template, and
    effective parameters in IndexedDB, associated with the authenticated user. The Service
    Worker retains the shell and requested static resources; the first visit requires a
    connection.
11. The PDF and pending results are sensitive data without additional encryption in
    IndexedDB. The UI warns about this before preparing the document; using a private device
    is recommended. The queue is deleted after the server accepts the result.
12. An offline analysis does not create a row in `jobs`, because that table tracks
    server-side work. The result remains in the local queue and is persisted when
    connectivity is restored. If the template is no longer active when retried, the API
    rejects it and the local result is retained for retry or manual recovery.

---

## 6. Data model

This HU **does not touch the database**. Download state lives in the browser:

| Storage | What it stores |
|---|---|
| Cache API | Model weights, by model identifier |
| IndexedDB | Offline document packages and pending analysis results (see assumptions 10–12) |
| Pinia store | In-memory download state: downloading, downloaded, progress, and errors |

**The database does not record downloads.** This is information about the user's device,
not the project.

---

## 7. Main happy path

### 7.1 Enter and check capability

1. The user opens the application.
2. The frontend runs the capability check:
   - `navigator.gpu` exists
   - Adapter and device are available
   - Estimated available GPU memory, based on reported system memory
   - `navigator.storage.estimate()` for available storage space
3. The UI stores the result and decides what to show:
   - **Compatible:** continue to the engine panel with the suggested model.
   - **Not compatible:** show the notice in section 8, SP-01.

### 7.2 Request permission and download

1. The user reaches the engine panel and selects a model.
2. The UI detects that the model is **not** in the cache.
3. A modal appears with the estimated model size and duration, explains that the model is
   downloaded once, and clarifies that analysis runs locally while saved PDFs are archived
   in private project storage.
4. The user clicks "Download model."
5. The UI calls `navigator.storage.persist()` **inside the click handler** (the browser
   requires user interaction).
6. The UI starts the download with WebLLM and shows progress:

```
Downloading Llama-3.2-3B-Instruct…  43%  (950 MB of 2.2 GB)
About 4 minutes remaining
```

7. When it finishes, the UI confirms: "Model ready. It will stay on this device, so you
   will not have to download it again."
8. The UI offers "Delete model" in settings for anyone who wants to free up space.

### 7.3 Subsequent visits

1. The user opens the application again.
2. The capability check finds the model in the cache.
3. The UI shows "Model ready" and does not download anything. **The application works
   offline.**

---

## 8. Sad paths

| # | Scenario | System behavior | Code |
|---|---|---|---|
| SP-01 | The browser **does not support WebGPU** | Clear notice on entry: "Your browser cannot run the analysis on your device. Use Chrome or Edge on a desktop computer." Continuing to analysis is **not** allowed | blocked in the UI |
| SP-02 | The browser supports WebGPU, but the model **does not fit** in VRAM | Notice with figures: "This model needs 3.4 GB and your device reports 2.1 GB." Offer one that fits | 200 with warning |
| SP-03 | The download **fails due to network loss** midway | Cancel, show the error, and offer a retry. Clear the partial cache: an incomplete cache is unusable | UI error |
| SP-04 | The download **exceeds the timeout** (10 min) | Cancel with a clear message | UI error |
| SP-05 | `navigator.storage.persist()` **is denied** | Download the model anyway, but **do not guarantee** that it survives closing the browser. The UI says: "Your browser does not allow the model to be saved; you will have to download it next time" | warning |
| SP-06 | There is not enough disk space | Detect through the download error. The message says how much is needed and how much is available | UI error |
| SP-07 | The cached model **is corrupted** (download interrupted in another session) | WebLLM fails to load. The UI detects that initialization is impossible, **clears the cache**, and downloads again | error with automatic recovery |
| SP-08 | The browser requires a restart to enable WebGPU | Show the notice and a link to the browser documentation | warning |
| SP-09 | The user **deletes the model** manually | The next run downloads it again. This is the correct behavior | normal download |

---

## 9. Edge cases and "stupid" cases

### Edge cases

| # | Case | System behavior |
|---|---|---|
| EC-01 | The device reports 0 MB of VRAM | Treat as "unknown VRAM": do not block; suggest the smallest model |
| EC-02 | The browser exposes system memory, but the derived GPU-memory estimate is high | Apply the 25% safety margin. This is a heuristic, and the model may fail at runtime: the UI says so |
| EC-03 | The user opens the app in two tabs at once | Both detect the cache. If one is downloading, the other waits. WebLLM does not support two engines from the same origin at once |
| EC-04 | The cache has the model, but with **another version** | Compare the version identifier. If it does not match, download again |
| EC-05 | The device is a phone with WebGPU | It works, but with 4 GB of RAM, the reasonable choice is the 1B model. The suggestion accounts for this |
| EC-06 | The user changes models | Download the new one. **Do not automatically delete the old one**: it takes up space. The UI says so and offers to clear it |
| EC-07 | The application is used offline after the first download | The entire pipeline works: extraction, analysis, and local result storage. Only sending results to the server fails; they remain queued **in IndexedDB** |

### The offline queue

`[DECIDED]` **The offline results queue lives in IndexedDB.** Not in `localStorage`:
a 100-page document has 50 chunks, and their summaries and structured data do not fit in
the ~5 MB `localStorage` limit. IndexedDB has no such limit.

Three rules:

1. **The queue survives closing the tab.** IndexedDB is persistent; `localStorage` is too,
   but the size limit, not persistence, matters here.
2. **The client manages session renewal.** If the JWT expires during the network outage,
   the queue waits for the Supabase SDK to renew the token. Do not retry requests with an
   expired token: wait for renewal.
3. **Do not mark the work `interrupted` while it was offline.** The server cannot know
   that the client was disconnected. That is why the heartbeat window is 2 minutes and
   expiration is lazy (ADR-24): if the client returns before anyone checks the work, it
   resumes without ever appearing abandoned.

> **`pdf.js` is bundled locally.** If it were loaded from a CDN, offline mode would not
> work: extraction would fail because of a network dependency that is unavailable. See
> I-09 in the validation report.

### "Stupid" cases

| # | Case | System behavior |
|---|---|---|
| CE-01 | The user clicks "Download" ten times | Disable the button while downloading. Only one download occurs |
| CE-02 | The tab closes halfway through the download | Cancel the download. On return, detect the partial cache as invalid and clear it |
| CE-03 | The user navigates to another page during the download | The download continues in the Web Worker. State remains in the store |
| CE-04 | The browser is in private mode | `navigator.storage.persist()` is usually denied. Download the model in every session. The UI warns the user |
| CE-05 | The user requests a model that does not exist in the WebLLM catalog | Do not show it in the UI. If it arrives through another route, fail the download with a clear error, not a network error |
| CE-06 | The cache is full of other sites' data | The browser may discard the cache for lack of space. The UI detects that the model is missing and downloads it again |

---

## 10. Acceptance criteria

### CA-01: Capability is checked before selecting a file
**Given** a user entering the application
**When** the main screen loads
**Then** the WebGPU and storage checks have already run
**And** the result determines what is shown
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `frontend/src/App.spec.ts::checks device capability when the application starts`; `useCapabilitiesStore.detect()` also obtains the browser's storage estimate.

### CA-02: The message without WebGPU is useful
**Given** a browser without WebGPU support
**When** the user tries to analyze
**Then** they see a message that **says what is missing, why, and what to do**: use Chrome or Edge
**And** they do not see a blank screen or a generic error
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `frontend/src/components/ModelOnDevice.spec.ts::blocks analysis and does not offer a download when WebGPU is unavailable`; `frontend/src/services/capabilities.spec.ts` verifies the unsupported-WebGPU capability result.

### CA-03: Download requires consent
**Given** a model that is not in the cache
**When** the user reaches the panel
**Then** they see a modal with the size, estimated time, and that it happens only once
**And** the download does **not** start until they click the button
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `frontend/src/components/ModelDownloadDialog.spec.ts::asks for consent and explains the download size, duration, and one-time download`.

### CA-04: Persistence is requested during the interaction
**Given** the download button
**When** the user clicks it
**Then** `navigator.storage.persist()` is called **inside the click handler**
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `frontend/src/views/ModelConfigView.spec.ts::requests persistent storage from the download click handler` verifies the persistence request behavior.

### CA-05: Progress is visible
**Given** a download in progress
**When** the user views the screen
**Then** they see the percentage, downloaded bytes, and an estimate of the remaining time
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `frontend/src/views/ModelConfigView.spec.ts::shows download percentage, bytes, and remaining time`.

### CA-06: Cookies are not used for the model
**Given** the frontend code
**When** searching for where the model is stored
**Then** Cache API or IndexedDB is found
**And** there is **no** write to `document.cookie` containing model weights
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `frontend/src/services/browserAnalysisEngine.spec.ts::stores model weights in the browser cache, never in cookies`.

### CA-07: The second visit does not download
**Given** an already-downloaded model
**When** the user opens the application again
**Then** there is no download and the model is initialized from the cache
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `frontend/src/stores/downloads.spec.ts::recognizes a cached model on a later visit without downloading it`.

### CA-08: A failed download is cleaned up
**Given** an interrupted download
**When** the user retries
**Then** the partial cache is cleared before retrying
**And** no "corrupt model" error remains persisted
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `frontend/src/stores/downloads.spec.ts::clears a partial download before retrying`.

### CA-09: VRAM is a suggestion, not a blocker
**Given** a model that does not fit the device
**When** the user selects it
**Then** they see a notice with the figures
**And** saving the configuration does **not** fail
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `frontend/src/views/ModelConfigView.spec.ts::warns with the memory estimate without blocking save`.

### CA-10: Space can be freed
**Given** a downloaded model
**When** the user clicks "Delete model"
**Then** the cache is cleared and space is freed
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `frontend/src/components/ModelOnDevice.spec.ts::frees up space by removing the model from the cache`.

### CA-11: Local analysis works offline
**Given** a device with the model already downloaded and no connection
**When** the user analyzes a document
**Then** extraction and analysis complete
**And** the results are queued to be sent to the server when connectivity returns
**And** the queue is in **IndexedDB**, not `localStorage`: 50 chunks with their summaries and
structured data do not fit within `localStorage`'s limit
**And** the queue survives closing the tab
&nbsp;&nbsp;&nbsp;&nbsp;**PASS** — `frontend/src/views/DocumentAnalysisView.spec.ts::analyzes a prepared document offline and persists its result without API requests`; `frontend/src/services/analysisOutbox.spec.ts` verifies IndexedDB persistence, user isolation, reconnection sync, and retention after server rejection. The production build verifies that `service-worker.js` is published.

HU-05 verification on 2026-12-02: 51 focused frontend tests passed across 10 files, including
capability detection, storage persistence, model download/cache behavior, offline analysis,
and result synchronization. `npm run typecheck` and `npm run build` passed; the build also
ran the design-system verification. The build reports a large WebLLM chunk warning.
