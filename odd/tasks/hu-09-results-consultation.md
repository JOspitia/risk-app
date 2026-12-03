# HU-09 — Results Consultation

Objective: implement HU-09 on `feat/hu-09-results-consultation` (worktree), including the document listing, details, and analysis query without exposing the bucket path.
Delivery: one functional HU; runners: `uv run pytest` and `npm run test`.

## Specs

### S1 — Authorized scope
The user requested (translated): “I merged HU-08 into main and it is working; now I need you to implement HU-09 in the temporary project.” Implement HU-09 following `docs/HU/HU-09-RESULTS-CONSULTATION.md` in worktree `C:/Users/Johan/AppData/Local/Temp/risk-app-fix-json`, without touching the main working tree (which contains another person's uncommitted work).

### S2 — Backend: listing, details, and analysis
Apply CA-01 through CA-08 and CA-11 through CA-14 from `docs/HU/HU-09-RESULTS-CONSULTATION.md`:

- **Listing** (`GET /api/v1/documents`) with metadata pagination: `page` (default 1, clamped), `size` (default 20, maximum 100), and filters `status_filter` (`all | in_progress | completed | error | interrupted`), `scope_filter` (`my_documents | organization`), and `template_filter`.
- **Permission determines scope, not a fixed rule**: “An `analyst` requesting `scope = organization` **without** `analyses.view_all` receives their own list, not a 403: missing permission means fewer results, not an error.”
- **The output DTO is the security boundary**: `AnalysisResource` contains `document_id`, `total_chunks`, `executive_summary`, `risks`, `summaries`, and `template_version`; `ChunkSummaryResource` contains `index`, `pages`, and `summary`. “**Do not expose:** `user_id`, `hash_sha256`, `file_path`, internal `organization_id`, or any column not in the DTO. `file_path` is **most sensitive**: it is the private bucket path, and even though it is useless by itself, it has no reason to travel.”
- **Error paths**: 404 if the document does not exist or belongs to another organization (“RLS filters the row and the response does not confirm that the identifier exists”); 403 if the action permission is missing within the same organization (“The user already knows it exists: it is on their team. Hiding it adds no security”); 409 if the document has no archived file (“The document was analyzed but the file was not saved”); and 404 from the analysis endpoint if the analysis does not yet exist (“Do not return an empty analysis”).
- **Download** uses a one-hour signed URL (`signed_url_duration = 3600`) and requires `files.download`; if Storage returns 400 or 403, the UI detects expiration and requests a new URL.
- Chunk details are paginated with `max_chunks_per_request = 100` and identify the source page for each value.

### S3 — Frontend: listing and details
- `/documents` becomes the actual listing screen, with the design-system table, scope and status filters in the URL, empty state, and error state.
- `/documents/:id` becomes a full details screen showing the document, its status, analysis results (executive summary, risks with confidence and evidence pages), progress if processing, and a download button.
- `/documents/:id/analysis` (the screen introduced by HU-07) remains responsible for starting analysis; HU-09 does not change it, but the listing must link to it.
- “The filter lives in the URL” (CA-13): scope and status filters can be shared in a link.

### S4 — Verification
Acceptance criteria are tested, the backend revalidates client input (the client is not a trust boundary), and details never expose the bucket path (CA-14). Evidence is recorded in the HU and CHECKLIST.

## Tasks

- T1 | S2 | worker | backend: paginated listing with filters and metadata, details, analysis, chunk details, and download; the DTO is the security boundary.
- T2 | S3 | worker | frontend: listing and details with analysis results, URL filters, and empty state.
- T3 | S1-S4 | inline | complete verification, evidence in the HU and CHECKLIST, and commits.

## Log

- L1 (2026-11-29): “I merged HU-08 into main and it is working; now I need you to implement HU-09 in the temporary project.”
- L2 (2026-11-29): Work was done in a separate worktree (`C:/Users/Johan/AppData/Local/Temp/risk-app-fix-json`) based on `main` with HU-08 merged, to avoid mixing with uncommitted work in the main tree. Branch `fix/json-truncado` (the JSON truncation fix, manually validated by the user) remains separate and unmerged.
- L3 (2026-11-29): The worktree has no `frontend/.env` (it is gitignored): run the frontend suite there with `VITE_*` environment variables. The worktree API uses the same keys as the running API (read from the live container).
