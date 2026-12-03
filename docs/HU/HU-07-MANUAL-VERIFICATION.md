# HU-07 — Manual Verification

> How to walk through a document analysis manually and what to check at each step. This is the
> counterpart to `docs/HU/HU-07-DOCUMENT-ANALYSIS.md`: the user story says what must happen;
> this document says how to verify it.

---

## 1. Before you start

| Requirement | How to verify it |
|---|---|
| The API is running | `http://localhost:8000/health` returns `{"success":true,...}` |
| The local database is running | `supabase status` lists the services |
| **The model is downloaded on the device** | The model appears as "downloaded" at `/model`. This is the only prerequisite: analysis will not start without it |
| An active template exists | `GET /api/v1/templates/active` returns 200. It provides the prompt instruction and schema |

> The model is several gigabytes. The first download takes time; that belongs to HU-05, not
> this user story.

---

## 2. The walkthrough

1. **`/documents/new`** -> choose a PDF -> "Archive PDF." The screen validates the PDF
   signature, calculates its SHA-256 hash, and counts its pages in the browser. A summary
   card appears with the name, size, and page count.
2. After archiving, **"Analyze document"** appears -> `/documents/:id/analysis`.
   (The other entry point is the button on the details page, at `/documents/:id`.)
3. The screen **prepares**: it requests the active template and checks the model.
4. "Analyze" -> **extraction** (the text of each page is extracted from the PDF in the browser) ->
   **block N of M** (each block is analyzed with the model) -> **reduce** (partial summaries
   are consolidated) -> **saving** (the result is sent).
5. At the end: the **executive summary** and the list of **risks**, each with a title,
   description, confidence level, and **evidence pages**.

A 182-page document produces around 60–80 blocks: **it takes minutes**. The screen warns
the user before starting. Taking time does not mean the application is hung.

---

## 3. What to check at each stage

| Stage | On screen | What it means if it does not advance |
|---|---|---|
| Preparing | Requests the template and checks the model | No active template: API returns 422. No model: the screen explains this and prevents starting |
| Extraction | "Extracting text" | For a scanned PDF, it reports that no selectable text is available and **persists nothing** (SP-01) |
| Block N of M | Current block and total | If it gets stuck, an error explains why; analysis stops and a partial analysis is not saved |
| Reduce | "Consolidating summaries" | This is the shortest stage: it groups the partial summaries and produces the executive summary |
| Saving | "Sending result" | A failure here leaves the result **in the browser**: a button lets you resend without analyzing again (SP-09) |

---

## 4. How to identify failures

| Screen message | What happened | What to do |
|---|---|---|
| "This document has no selectable text. It needs OCR, which is not yet available." | The PDF is scanned (it has no text layer) | This is expected (SP-01). OCR is not available in v1 |
| "The model did not produce a valid response after 2 retries. Last error: ..." | The model returned content that does not match the schema | The final message includes validation details (SP-02). If repeated, the template and model may be incompatible |
| "Context window exceeded (prompt: N tokens; window: M tokens)" | The actual prompt exceeds the model's context window | Map already accounts for output and schema; an unusually long page is processed alone and may exceed the limit. Do not share the PDF text |
| "Non-standard rejection (type: String; characters: N)" | WebLLM serialized a worker error as a string that does not match a known cause | Share only this sanitized message; do not copy the original rejection or document text |
| `GrammarMatcherInitError` | WebLLM could not initialize constrained output; the adapter tries free-form JSON and then text with local validation | Retry with the updated version; if it persists, share the visible error without attaching the PDF or its contents |
| `Invalid JSON (finish_reason=length; output_tokens=N/MAX; characters=N)` | Generation hit a limit before completing the JSON | `output_tokens` compares generated tokens with `max_tokens`; do not share the JSON or PDF text |
| `Invalid JSON (finish_reason=length; output_tokens=1536/1536; characters=4052)` with Llama 3.2 1B | Manual failure confirmed on 2026-11-29, even after reducing the output reservation and using one request for a page | This limitation is pending a later fix; the HU-07 PR does not claim this real case is resolved. Do not attach the PDF or text |
| "Analysis exceeded the one-hour total time limit and stopped..." | The document did not fit within the time limit | Already analyzed blocks are not lost (SP-05) |
| "Storage rejected the upload..." / "Could not upload the PDF..." | The browser could not write to Storage | Check permissions or RLS (SP-06) |
| 422 when saving | The backend revalidated and rejected the result | The message identifies the failure: duplicate keys, out-of-range evidence page, mismatched block count, or `data` that does not match the template |

---

## 5. In the browser network tab

This is how to verify that **the document does not leave the device** (CA-10):

| Request | What it carries | What you should see |
|---|---|---|
| `GET /api/v1/templates/active` | The template | Normal; it contains no document content |
| `GET /api/v1/documents/{id}/download` | Nothing | Returns a **signed URL** valid for one hour |
| `GET` to that URL (Storage) | The PDF | It goes **directly to Supabase Storage**, not to the API. This is the only time the PDF bytes are transferred |
| `POST /api/v1/documents/{id}/analysis` | **The processed result** (executive summary, risks, and block summaries) | The only POST with content; it carries the result, not the PDF |

There must be **no** POST containing the PDF bytes and no request sending the extracted text.

---

## 6. In Supabase Studio

| Where | What to check |
|---|---|
| Storage -> bucket `documents` | The object `{organization_id}/{user_id}/{document_id}.pdf`. Studio may report that it cannot preview the file; this is expected because the bucket is private and the signed URL is issued **as an attachment** (not opened inline) |
| Table editor -> `document_analyses` | One row per document, with `executive_summary`, `risks`, and `total_chunks` |
| Table editor -> `chunks` | One row per block, with `chunk_index`, `start_page`, `end_page`, and its `summary` |
| Table editor -> `documents` | `status = 'completed'` |
| Table editor -> `audit_log` | The `document.analyzed` event |

---

## 7. What is not available yet (and why this is not a failure)

| Item | Planned in |
|---|---|
| The **document list** and details page with results | **HU-09**. That is why there is no way to open a document from a list yet: the entry point is the button shown after archiving |
| The persisted **job**, queue, polling panel, and retry of an interrupted job | **HU-08**. Here, analysis progress is reported on screen, not by the server |
| The **specific risk fields** | **PP-13**: the seeded template is generic. The wrapper (`key`, `title`, `description`, `data`, `evidence`, `confidence`) is already final |
| **Token-based subdivision** of a block (SKILL 10.2.2) | It is handled using the block size derived from the model context window; the edge case is a page with a dense table |
| The **offline queue** (SP-09) | The result remains pending in the browser and can be resent with a button; the queued job belongs to HU-08 |
