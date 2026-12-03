# Product Context — Risk-app

> What the system does, who it is for, and its constraints. This document defines the
> **product**. Technical decisions (stack, architecture, folder structure) live in
> [ARCHITECTURE.md](ARCHITECTURE.md). Anything not yet defined lives in
> [PENDING-DECISIONS.md](PENDING-DECISIONS.md).

- **Status:** current
- **Last updated:** 2026-11-28
- **Source:** consolidated from `docs/legacy/DOCUMENT-ANALYSIS-PROJECT-ARCHITECTURE.ORIGINAL.md`

---

## Status conventions

Every relevant statement carries a marker. No statement in this document is unmarked.

| Marker | Meaning |
|---|---|
| `[DECIDED]` | Resolved. Implement it this way. Changing it requires an ADR in `ARCHITECTURE.md`. |
| `[PROPOSED]` | Team technical recommendation, pending user approval. |
| `[OPEN]` | Undefined. Work is blocked until resolved. |
| `[PENDING]` | A decision exists, but a **value** only the customer can provide is missing. Do not fill it with a plausible example. |

> `[PROPOSED]` and `[PENDING]` are not synonyms. `[PROPOSED]` means "this is what we
> propose; we need your confirmation." `[PENDING]` means "we know how to decide, but
> still need the value—for example, the risk field names." All four markers are defined as
> in `AGENTS.md` §1.2.

---

## 1. What it is

`[DECIDED]` A web platform for **uploading large private documents** (around 100 pages),
cleaning their content (ETL), extracting structured information with an LLM, and storing
the resulting records in a centralized database so authorized users can view and share
them from any browser.

The application domain is **document risk analysis**: the system does not merely extract
data; it interprets it as risks and produces an executive summary for each document.

Starting with HU-13, the result is **also managed**: each report/pentest groups
vulnerabilities for a service and version; a primary owner is assigned by default and can
be changed per vulnerability. Follow-ups per pentest, optional emails, and response PDFs
associated with the pentest or vulnerabilities are recorded. The pentest due date is
entered manually, with no automatic calculation or cadence. The model and cloning/versioning
rules remain subject to an ADR.

### 1.1 What it is NOT

- It is not a CRM or a document manager with long-term storage. The PDF is an analysis input,
  not the asset to preserve. `[DECIDED]`
- It is not a commercial multi-tenant system. There is one organization per team, not a
  billable tenant model. `[PROPOSED]`
- It does not send documents to third-party APIs. See section 3.

---

## 2. Users and scale

| Attribute | Value | Status |
|---|---|---|
| User count | ~200 | `[PROPOSED]` estimate, unconfirmed |
| Concurrency | Moderate; not everyone active at the same second | `[DECIDED]` |
| Access profiles | Administrator, Risk Analyst, Auditor | `[DECIDED]` |
| Sharing unit | Team / department (organization) | `[PROPOSED]` exact policy remains open (DP-04) |
| Identity | Supabase Auth | `[DECIDED]` ADR-05 |

---

## 3. Critical requirement: privacy

`[DECIDED]` **The original file and its confidential text must not be sent to public third-party
APIs** (OpenAI, Anthropic, Gemini, or an equivalent provider), except for the opt-in testing
exceptions documented in ADR-63 and ADR-66. ADR-66 is limited to the synthetic PDF approved
for the demo; the LLM for real documents must run in an environment controlled by the project.

`[DECIDED]` In version 1, **ETL and the LLM run in the browser**, and only extracted
results reach the server. The document is not processed on any server: no third-party or
project-owned API is called.

`[DECIDED]` **Exception: the file is archived.** The document is uploaded to private,
project-controlled storage (Supabase Storage, a private bucket, and RLS; authenticated
direct upload and a short-lived signed download URL) so it can be retrieved later. This
does not change **where** the document is analyzed, but it does mean **the file leaves the
user's device**.

**The critical requirement, in its final form:** the original file and its confidential
text are not sent to public third-party APIs. They may exist only in the project's own
infrastructure, with permission-based access control, encryption at rest, short-lived
signed URLs, and deletion on request. Analysis runs on the user's device, not on a server.

`[DECIDED]` **Making the engine replaceable is an implementation decision, not permission.**
If the customer has a contract with a model provider (Anthropic, OpenAI, or another), it
can be connected. But enabling it **changes the product's privacy posture**, so:

- **It is not the default.** The system starts with the local engine.
- **It requires its own ADR** documenting the provider, what data leaves, and who approved it.
- **It is never enabled silently**: the execution mode is selected and shown to the user.

The same applies to storage: if the customer has their own S3 or SFTP, it is connected as
another adapter. The system is built so these customer choices require **a new file, not a
new project**. Details are in
[ARCHITECTURE.md](ARCHITECTURE.md#95-deployment-profile-the-free-demo).

Technical consequences carried through to the code:

- The LLM call is a domain **outbound port**, and its only permitted implementation targets
  a local engine.
- No third-party HTTP client is instrumented on paths that handle document text.
- The file is stored in a **private bucket**, never a public one. Upload uses the native SDK
  with JWT and RLS; download uses a short-lived signed URL issued by the backend only when
  permission is present.
- Deleting the document also deletes the file. A database soft delete without deleting the
  object leaves a live PDF that the interface no longer shows: that is a leak.

---

## 4. Functional flow

`[DECIDED]` The main flow takes place **in the user's browser**. The server receives only
extracted and validated results.

```
[Authenticated user]
   |
   v
 1. Configure the AI engine (model, chunk size, overlap, context window, temperature, mode)
   |
   v
 2. Accept the model download notice (Cache API / IndexedDB)
   |
   v
 3. Select the private PDF from their device
   |
   v
 4. Browser ETL (Web Worker): pdf.js extracts the text and splits it into chunks
   |
   v
 5. Map phase: analyze each chunk separately -> structured JSON + partial summary
   |
   v
 6. Reduce phase: consolidate partial summaries -> document executive summary
   |
   v
 7. The frontend sends results to the API, which validates and persists them in batches
   |
   v
[Other authorized users view and share the results]
```

> **The PDF never passes through the API.** It is not uploaded to the server in the main
> flow: it goes directly from the browser to private storage, and the server stores document
> metadata and extracted results, never the file or its text. The file exists only in the
> project's private storage (ADR-20).

### 4.1 Map-Reduce over chunks

`[DECIDED]` The document is split into chunks using the **Map-Reduce** pattern:

- **Map.** Each chunk is processed independently and produces a partial risk summary.
  Independence avoids saturating the engine's context window and memory.
- **Reduce.** Partial summaries are consolidated to produce the executive summary for the
  complete document.

`[DECIDED]` **Reduce is hierarchical.** With the default chunk size, a 100-page document
produces around 50 partial summaries, which do not fit in a browser model's context window.
They are grouped into batches that fit, each batch is reduced, and the intermediate results
are reduced again. Documents up to ~200 pages fit in two levels.

### 4.2 Dynamic fields

`[DECIDED]` Instead of fixed columns for each risk, extracted fields live in **JSONB**
columns governed by an extraction-template table. Today, the template has one instruction
("Generate an executive risk summary"); tomorrow, questions or fields can be added from
the console **without changing code or migrating the database**.

### 4.3 AI engine configuration console

`[DECIDED]` The user sees an "AI Engine Settings" screen with sliders and selectors that
update configuration before analysis starts. Configuration is scoped to a user or an
organization.

| Parameter | Default value | Note |
|---|---|---|
| `model` | to be defined (DP-11) | Depends on the user's device capability |
| `execution_mode` | `browser_local` | `[DECIDED]` ADR-06 |
| `chunk_size_pages` | **3** | `[DECIDED]` Derived from the context window; see section 5.5 |
| `overlap_pages` | 1 | Consumes context; subtract it before dividing |
| `context_window` | 4096 | Default for browser models |
| `temperature` | 0.1 | Low, for risk analysis |

---

## 5. The LLM engine

### 5.1 Main path: in the user's browser

`[DECIDED]` The user's device acts as the AI server. After explicit consent and persistent
storage (`Cache API` / `IndexedDB`), the browser downloads the model once and runs all ETL
and analysis on its local GPU or CPU.

- **Pros:** maximum privacy (the document never leaves the device), no cloud GPU cost, free
  scalability, and compatibility with Vercel deployment without a long-running server.
- **Cons:** depends on customer hardware, a large initial download (1.5 GB to 3 GB), and
  requires WebGPU.

`[DECIDED]` **The target user is administrative staff without technical expertise.** This
sets a high bar for this path: model download must be guided, explaining what is happening
and why, and the system must detect device capability and **suggest** a model that fits. An
administrator who must choose between "Qwen3 1.7B" and "Phi-4-mini" is solving a system
problem, not their own.

### 5.1.1 Roles and permissions

`[DECIDED]` The system has a **role and permission system** whose purpose is to determine
**what information each signed-in user can view**. Sign-in alone is not enough: an
authenticated user may not be allowed to view an analysis, share a document, view the audit
log, or administer users.

The permission matrix lives in data, not code, so adding a permission does not require a
redeployment. Initial roles: `admin`, `analyst`, `auditor`. Details are in
[ARCHITECTURE.md](ARCHITECTURE.md#55-roles-permissions-and-user-creation).

User creation is also in scope: an administrator creates accounts, assigns roles and
organizations, and deactivates users, all from the application.

### 5.2 WebGPU coverage (verified 2026-11-27)

`[DECIDED]` WebGPU is enabled by default in the three major browser engines, but **not on
all platforms**. Estimated global coverage: **~88.6%** (86.83% full + 1.8% partial,
caniuse data from October 2026).

| Browser | Since | Platforms with WebGPU enabled by default |
|---|---|---|
| Chrome / Edge | 113 | Windows, macOS, ChromeOS. Android 121+ |
| Firefox | 141 | Windows. macOS only on Apple Silicon (145+). **Not on Linux, Intel Macs, or Android** |
| Safari | 26 | macOS Tahoe 26, iOS 26, iPadOS 26. **Not on macOS 15 or earlier** |
| Standard status | W3C Candidate Recommendation (September 2026 draft) | |

`[PROPOSED]` The remaining ~11% (Firefox on Linux or Intel Mac, Safari on earlier macOS,
older Android devices) needs an alternative path. This motivates the v2 server mode and DP-12.

### 5.3 Alternative path: project-hosted model — NOT IN v1

`[DECIDED]` **DP-11 was resolved as browser-only.** The project does **not** host the model.

The stated reason: the user is administrative staff and will not install an LLM or size a
GPU. The model is downloaded to the device through the browser, the only option requiring
no technical intervention from the user.

**Consequences of this decision to keep in mind:**

- v1 does **not need** a model server, GPU, dedicated memory, Python ETL worker, or server
  queue. Everything fits in Vercel (frontend + API) and Supabase (data). Operating cost is
  practically zero.
- **Users without WebGPU cannot use the application.** Global coverage is ~88.6%. Gaps:
  Firefox on Linux, Intel Macs, and Android; Safari on macOS 15 and earlier; Chrome on Linux
  without a compatible GPU. That ~11% is out of scope, and the application must say so
  explicitly and suggest Chrome or Edge rather than failing silently.
- **The first download is 1.5 to 3 GB.** This is the product's real friction point, not
  technical installation: administrative users need to understand what model they are
  downloading, its progress, and that it remains on their device for next time. The download
  interface must explain, show progress, and confirm persistence.
- Hosted mode remains **documented but unbuilt**, with the `job` contract prepared so
  adding it does not affect use cases.

### 5.4 Candidate browser models

`[DECIDED]` Use WebLLM's precompiled models (`@mlc-ai/web-llm`), quantized to 4 bits.
Estimated VRAM from MLC's official list (verified 2026-11-27):

| Model | Estimated VRAM | Context | Note |
|---|---|---|---|
| `gemma3-1b-it-q4f16_1-MLC` | 711 MB | 4K | Lightest with useful capability |
| `Llama-3.2-1B-Instruct-q4f16_1-MLC` | 879 MB | 4K | Devices with very limited VRAM |
| `Qwen3-0.6B-q4f16_1-MLC` | 1.4 GB | 4K | Thinking mode generates extra tokens; not recommended for strict extraction |
| `Qwen3.5-0.8B-q4f16_1-MLC` | 1.6 GB | 4K | |
| `Qwen3-1.7B-q4f16_1-MLC` | 2.0 GB | 4K | |
| `gemma-2-2b-it-q4f16_1-MLC` | 1.9 GB | 4K | |
| `Llama-3.2-3B-Instruct-q4f16_1-MLC` | 2.2 GB | 4K | Good capacity / VRAM balance |
| `Phi-4-mini-instruct-q4f16_1-MLC` | 3.4 GB | 4K | Strong at structured extraction |
| `Qwen3-4B-q4f16_1-MLC` | 3.4 GB | 4K | Thinking mode increases latency |
| `gemma-4-E2B-it-q4f16_1-MLC` | 3.3 GB | 4K | Requires `shader-f16` |

`[PROPOSED]` The recommended engines for structured extraction are **Phi-4-mini** or
**Llama-3.2-3B**: Qwen's "thinking" mode generates reasoning tokens that consume context
and slow extraction without helping with a fixed schema.

> Implementation note: the browser does not use cookies to store the model (they support
> only 4 KB). An explicit-consent modal enables `navigator.storage.persist()` and stores
> the weights in Cache API / IndexedDB until the user chooses to clear their data.

### 5.5 The constraint that defines chunk size

`[DECIDED]` **Chunk size is derived from the model's context window.**

Browser models have a default context window of **4096 tokens**. A 10-page chunk of dense
text is around 4,000 to 6,000 tokens and will not fit. With the original 10-page value, the
call is truncated and the failure appears as "the model returns garbage," not "the chunk
is too large."

```
tokens_per_page  ~= 600 to 900   (estimated; calibrated with real documents)
reserved_tokens  = instruction + JSON schema + expected output tokens
pages_per_chunk = floor((context_window - reserved_tokens) / tokens_per_page)
```

With a 4K window and 1,200 reserved tokens, ~2,900 useful tokens remain: **3 pages per
chunk**. That is the default. `context_window` is a model property, not a freely chosen
global parameter.

---

## 6. Central storage

`[DECIDED]` **Supabase** (PostgreSQL + Auth + RLS) is the single source of truth for
authorized users.

- **Recommended plan:** Supabase Pro (~$25/month) for production: 8 GB database, no
  inactivity pauses, daily backups, and a larger connection pooler. `[PROPOSED]`
- **RLS on every table** containing user data, filtering by `auth.uid()` or
  `organization_id` depending on scope. `[DECIDED]`
- **Batch insertion:** send a document's extracted records in one request, not hundreds of
  individual requests. `[DECIDED]`

The complete data model is in [ARCHITECTURE.md](ARCHITECTURE.md#5-data-model).

---

## 7. Requirements

### 7.1 Functional

| ID | Requirement | Status |
|---|---|---|
| RF-01 | Authenticate the user and resolve their organization, role, and data scope | `[DECIDED]` |
| RF-02 | Configure the AI engine per user or organization before analysis | `[DECIDED]` |
| RF-03 | Select a PDF from the user's device and record its metadata (name, pages, hash) without the file leaving the device | `[DECIDED]` |
| RF-04 | Extract and clean the document text in the browser | `[DECIDED]` |
| RF-05 | Split the document into chunks sized according to the context window | `[DECIDED]` |
| RF-06 | Analyze each chunk and extract valid structured fields | `[DECIDED]` |
| RF-07 | Consolidate partial analyses into a hierarchical executive summary | `[DECIDED]` |
| RF-08 | Persist the document, chunks, and analyses, using batch insertion | `[DECIDED]` |
| RF-09 | List and retrieve documents and results, with pagination and filtering by scope | `[DECIDED]` |
| RF-10 | Apply the agreed visibility policies | `[DECIDED]` DP-04 (closed). ADR-30, ADR-33 |
| RF-11 | View and edit extraction templates without migrating the database | `[DECIDED]` |
| RF-12 | Report processing status (in progress / completed / error) | `[DECIDED]` |
| RF-13 | Detect device capability and explain when browser mode is not viable | `[DECIDED]` |
| RF-14 | Provide a path that works for users without WebGPU | `[DECIDED]` DP-11 (closed): **browser only**, with no hosted mode. ADR-19. The path requires a device with WebGPU; there is no alternative in v1 |
| RF-15 | Apply a **role and permission system** that determines what information each user can see | `[DECIDED]` |
| RF-16 | **Administer users**: create accounts with first and last names, email, and an autogenerated password sent by email; assign a role and organization; deactivate accounts | `[DECIDED]` |
| RF-17 | Report analysis progress: **percentage, current step, and elapsed time** | `[DECIDED]` |
| RF-18 | Record the **list of activities** performed during analysis | `[DECIDED]` |
| RF-19 | Deliver the result as JSON containing per-chunk summaries plus the executive summary, mapped by DTO | `[DECIDED]` |
| RF-20 | Allow users to select and configure the engine model from a panel | `[DECIDED]` |
| RF-21 | Resume an interrupted analysis (the user closed the tab) without manual intervention | `[DECIDED]` |
| RF-22 | **Archive the document** in private storage, with permission-based access control | `[DECIDED]` |
| RF-23 | **Download** the document through a temporary link, only for users with permission | `[DECIDED]` |
| RF-24 | Reanalyze an archived document when the template changes, without requesting the file again | `[DECIDED]` |
| RF-25 | Delete the file from storage when deleting the document | `[DECIDED]` |
| RF-26 | **Manage a risk's lifecycle**: status, owner, target date, and acceptance decision | `[DECIDED]` HU-13, PP-15 |
| RF-27 | **View the risk portfolio**: summary, searchable and filterable list, follow-up queue, and acceptances | `[DECIDED]` HU-13 |
| RF-28 | **Record risk follow-ups** in an append-only history | `[DECIDED]` HU-13 |
| RF-29 | **Group vulnerabilities by report/pentest**, organized by service and version, with a primary owner and optional manually entered due date | `[DECIDED]` HU-13, PP-24/25/26; ADR-54. Each PDF is a report, and its findings are associated with its document |
| RF-30 | **Record pentest follow-ups**, selecting one or more vulnerabilities, and allow optional email delivery | `[DECIDED]` HU-13; SMTP and a base template are implemented. Custom templates remain open in PP-27 |
| RF-31 | **Attach multiple private response PDFs to a pentest or vulnerability** and view them from follow-ups | `[DECIDED]` HU-13, ADR-61/65; private bucket, 50 MB limit, and permission/RLS-based access |
| RF-32 | **Generate general or detailed vulnerability reports** in Excel, JSON, or CSV | `[DECIDED]` HU-13, ADR-62; only data visible to the account, through an authenticated API and RLS |
| RF-33 | **Edit pentest metadata** (service, version, name, owner, report date, and due date) without changing individual vulnerability owners | `[DECIDED]` HU-13, ADR-64; requires `risks.manage` and RLS |

### 7.2 Non-functional

| ID | Requirement | Status |
|---|---|---|
| RNF-01 | The original document and its text never reach any third-party API; the only place they may exist is the project's infrastructure | `[DECIDED]` |
| RNF-02 | Analysis does not block the user: it runs on their device or in an asynchronous queue, never in the request thread | `[DECIDED]` |
| RNF-03 | The backend must respond within the time of a normal request, not the duration of the analysis | `[DECIDED]` |
| RNF-04 | Data isolation between users and organizations | `[DECIDED]` |
| RNF-05 | AI engine configuration takes effect without redeployment | `[DECIDED]` |
| RNF-06 | Traceability: who uploaded which document, when, and with what configuration | `[DECIDED]` |
| RNF-07 | Extracted fields are validated against a schema; invalid JSON does not reach the database | `[DECIDED]` |
| RNF-08 | The backend is stateless and portable across function platforms | `[DECIDED]` ADR-04 |
| RNF-09 | Reported progress is monotonic: it never goes backward | `[DECIDED]` |

---

## 8. Glossary

| Term | Meaning in this project |
|---|---|
| Document | Analyzed PDF. Analysis input, not an asset to preserve |
| Chunk | Segment of N document pages, the unit of analysis in the Map phase |
| Extraction template | Versioned, dynamic JSONB schema of fields to extract |
| Execution mode | Where the LLM runs: the user's browser or a project-hosted server |
| Analysis | Consolidated result for a document (Reduce phase) |
| Organization | Data-sharing unit (team or department) |
| RLS | PostgreSQL Row Level Security, applied through row-level policies |

---

## 9. References

- Original, unprocessed document: `docs/legacy/DOCUMENT-ANALYSIS-PROJECT-ARCHITECTURE.ORIGINAL.md`
- Technical decisions: [ARCHITECTURE.md](ARCHITECTURE.md)
- Method and code contracts: [../SKILL.md](../SKILL.md)
- Open questions: [PENDING-DECISIONS.md](PENDING-DECISIONS.md)
