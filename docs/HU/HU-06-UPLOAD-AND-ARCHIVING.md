# HU-06 — Document Upload and Archiving

## Header

- **HU ID:** `HU-06`
- **Date:** 2026-11-27
- **Status:** Complete; acceptance criteria verified against the local stack on 2026-12-02. Native upload with the browser SDK is current (ADR-45); the document is registered without creating a job (PP-22, ADR-47).
- **Covers:** RF-03 (select a PDF and register its metadata without the file leaving the device, except for archiving), RF-22 (archive the document in private storage)
- **Related ADRs:** ADR-20 (Supabase Storage, private bucket, direct upload), ADR-15 (hash as content identity), ADR-45 (native Storage SDK), ADR-76 (retry may replace metadata and content only before archiving)
- **Blocks:** HU-07 (analysis), HU-08 (tracking)
- **Blocked by:** HU-01 (session), HU-02 (permissions)

---

## 1. Title and description

**Title:** HU-06 — Document Upload and Archiving

**Description:** Allow a person to **select a PDF from their device**, register it in the
system, and archive it in the project's private storage.

The file **is not processed on the server**: it is uploaded directly from the browser to
storage, without passing through the API. The backend validates and registers the metadata;
the browser's native SDK transfers the file with the Supabase JWT and RLS; the backend
confirms and links it.

The PDF is archived for a reason other than analysis: **to return to it**. An analyzed
document can be analyzed again with another template without requesting the file again.

**Upload and analysis are independent.** Upload is archiving; analysis takes place in the
browser. Either can fail without causing the other to fail.

---

## 2. Scope and out of scope

### In scope

| # | Capability |
|---|---|
| 1 | Select a PDF from the device |
| 2 | Calculate the SHA-256 hash and page count in the browser |
| 3 | Validate the actual type (magic bytes) and size before registration |
| 4 | Create the document and return the private Storage path |
| 5 | Upload the file directly from the browser to storage |
| 6 | Confirm the upload and link the path to the document |
| 7 | Detect a duplicate document by hash |
| 8 | Download the file using a short-lived signed URL |

### Out of scope

| # | Out of scope | Covered in |
|---|---|---|
| 1 | Extract PDF text | HU-07 |
| 2 | Analyze with the LLM | HU-07 |
| 3 | OCR for scanned documents | Out of v1 scope (ADR-11) |
| 4 | Edit or convert the file | Out of scope |
| 5 | Share the document with another user | HU-09 |
| 6 | Delete the document and its file | HU-12 |

---

## 3. Blockers and dependencies

### What BLOCKS this HU

- **HU-01** (session), **HU-02** (permissions: `documents.analyze`, `files.download`).

### This HU BLOCKS

- **HU-07:** analysis requires the registered document.
- **HU-08:** the registered document is required to open a job through its own workflow.
- **HU-10:** reanalysis requires the archived file.

---

## 4. Variables and configuration

| Parameter | Default | Note |
|---|---|---|
| `MAX_UPLOAD_MB` | `50` | Bucket limit on the Free plan |
| `ALLOWED_MIME_TYPES` | `application/pdf` | The bucket enforces this with `allowed_mime_types` |
| `PDF_SIGNATURE` | `%PDF-` | The browser validates the signature, not the extension |
| `STORAGE_PATH_PREFIX` | `{organization_id}/{user_id}/` | The object path encodes the scope |
| `STORAGE_OBJECT_NAME` | `{document_id}.pdf` | Never the client's original filename |
| `SIGNED_URL_TTL_SECONDS` | `3600` | Download |
| `UPLOAD_TIMEOUT` | Supabase SDK | `upload()` does not expose upload progress percentage |

---

## 5. Assumptions

1. The **original filename is not sent to the server** as the object name. It is stored as
    metadata (`file_name`), and the object is named `{document_id}.pdf`. A client
   filename may contain paths, quotation marks, or characters that break things.
2. The **SHA-256 hash is calculated in the browser**, using the Web Crypto API. It is the
   same algorithm the server would use and avoids uploading the file twice (once for the
   hash and once for the file).
3. The **page count** is obtained with `pdf.js` in the browser, before upload. The server
   does not need it to archive the file.
4. The **type is validated using magic bytes**, not the extension. A `.pdf` file that is
   actually an `.exe` is rejected.
5. **The upload does not pass through the API.** A Vercel function request body is limited
   to 4.5 MB, and a 100-page PDF is much larger.
6. Upload is authenticated with the current Supabase session; there is no temporary upload
    URL. RLS requires the `documents.analyze` permission, the user's prefix, and a
   registered document.
7. The **document is created before its file is uploaded**. If upload fails, the document
   remains registered without an archived file. A retry may select a repaired PDF with
   different metadata or content: the API updates the existing document metadata and
   reuses its ID, provided it is still unarchived. A hash already assigned to another live
   document remains a duplicate conflict. Once archived, the document metadata and object
   cannot be replaced by this retry flow. If Storage saved the object but the response was
   lost, confirmation checks its metadata and recovers the result. The backend conditionally
    updates only while `file_path IS NULL`, using the actor's JWT and existing RLS; no
   database migration is required (ADR-76).
8. The **hash identifies the content**: uploading the same file twice by the same person
   is detected as a duplicate. `[PROPOSED]` The second use is not blocked: the user is
   notified and may continue, because it may be an analysis with another template.
9. Analysis **requires the PDF to be archived first**. The browser and API reject analysis
   until the archive is confirmed; this prevents a pending-file retry from replacing the
   source of an existing analysis.
10. The **file is deleted together with the document**. A soft delete in the database
    without deleting the object leaves a live PDF that the interface no longer shows.

---

## 6. Data model

The `documents` table records `file_name`, `sha256_hash`, `file_path`, `size_bytes`,
`mime_type`, `total_pages`, `status`, `archived_at`, and ownership fields. These columns
are defined in migration `001_initial_schema.sql`; migration `004_bucket_and_storage.sql`
creates the private `documents` bucket with a 50 MB limit and PDF MIME restriction.

**Invariant:** `file_path IS NOT NULL` means that the file is archived. A document with
`file_path IS NULL` remains registered but is not ready for analysis; the UI communicates
that the PDF must be archived first.

### Bucket policies

```sql
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('documents', 'documents', false, 52428800, array['application/pdf']);
```

Policies on `storage.objects` resolve the scope **by prefix**, without a lookup table. The
migrations are the source of truth: `004` (bucket and initial policies), `018` (read access),
`019` (permission-checked browser upload), and `020` (rewrite for retries). Upload requires
`documents.analyze`, the caller's organization/user path prefix, and a registered, unarchived
document. Retry may rewrite the object only while `file_path IS NULL`.

---

## 7. Main happy path

### 7.1 Select the file

1. The user clicks "Analyze document."
2. The browser opens the file picker. `application/pdf` is accepted.
3. When a file is selected, the frontend, **in the browser**:
   - reads the first bytes to verify the PDF magic bytes,
   - calculates the SHA-256 with Web Crypto,
   - opens the PDF with `pdf.js` to count pages.
4. The UI displays a card with the name, page count, size, and a notice that the file will
   be archived.

### 7.2 Register the document and obtain the path

1. The frontend calls `POST /api/v1/documents` with the file name, hash, pages, and size.
2. The use case checks `documents.analyze`.
3. The backend validates the size and declared type. If invalid, it responds with 413 before
   creating the document; browser validation rejects invalid PDF signatures before upload.
4. The backend checks the hash: if this person already has a document with the same
   content, it responds with 409 and a reference to the existing document.
5. The backend creates the document (`status = in_progress`). It does not create a job: the
   job is created when the user starts analysis through HU-08's own flow (PP-22, ADR-47).
   On retry, the API updates the existing document metadata and retains its `document_id`
   only if the PDF has not been archived; it rejects a hash already assigned to another
   live document. This conditional update uses the actor's JWT and existing RLS (ADR-76).
6. The backend returns the private path `{organization_id}/{user_id}/{document_id}.pdf`;
   it does not sign or return an upload URL.
7. It responds with `201`:

```json
{
  "success": true,
  "message": "Document registered. Upload the file to archive it.",
  "data": {
    "document_id": "d81f...",
    "path": "c41a.../9b2e.../d81f....pdf"
  },
  "errors": null,
  "timestamp": "2026-11-27T14:00:00Z"
}
```

### 7.3 Upload the file

1. The browser calls `supabase.storage.from('documents').upload(ruta, file)`; the SDK
   attaches the session JWT and Storage evaluates RLS.
2. The UI indicates that the upload is in progress; `upload()` does not expose percentage
   progress.
3. The browser calls `POST /api/v1/documents/{id}/file` to confirm.
4. Before confirming, the backend **queries the object's metadata** in Storage: existence,
   actual `size_bytes`, and stored `content_type`. If these do not match what the client
   declared, it responds with 409 and does not save the path. The backend generates the
   path; the client does not.
5. The backend saves `file_path`, `size_bytes`, and `archived_at`.
6. It responds with 200.

> **Why the backend does not validate magic bytes.** It never sees the file: the PDF is
> uploaded directly from the browser to the bucket, and the function only receives JSON
> with metadata. The actual type is validated **in the browser**, before upload, and the
> bucket restricts permitted MIME types (`allowed_mime_types = ['application/pdf']`).
> Documenting a check the backend cannot perform would claim a defense that the code does
> not implement. See I-07 of the validation report.

> **CORS in Supabase Storage.** An authenticated request from the frontend origin requires
> Storage to allow `POST`, `GET`, and `HEAD` from the application's origins. Without this,
> upload fails in production with a CORS error, not a permissions error. This is part of
> Supabase project configuration, not code. See I-09 of the validation report.

### 7.4 Download later

1. The user requests the file from the document details.
2. The UI calls `GET /api/v1/documents/{id}/download`.
3. The backend checks `files.download`.
4. It responds with a signed URL valid for 1 hour.
5. The browser opens it and downloads the file.

---

## 8. Sad paths

| # | Scenario | System behavior | Code |
|---|---|---|---|
| SP-01 | The file **is not a PDF** (different magic bytes) | The frontend detects it before upload. If it reaches the backend, the backend rejects it | 415 |
| SP-02 | The file **exceeds the size limit** | Rejected before registering the document | 413 |
| SP-03 | The **hash already exists** for this person | 409 with a reference to the existing document and the option to continue | 409 |
| SP-04 | The **upload fails** because of a network error | Up to 2 attempts are made per action. The document remains registered and the UI lets the user start another retry action | UI error |
| SP-05 | The Supabase session is no longer valid | Storage rejects the upload; the user must sign in again | 401 |
| SP-06 | The bucket's RLS policy **rejects** the upload | Storage returns 403; check permission, prefix, and registered document | 403 |
| SP-07 | The user **lacks** the `documents.analyze` permission | 403 on the `POST` | 403 |
| SP-08 | The document **has no file** and a download is requested | 404 with the message "This document has no archived file" | 404 |
| SP-09 | The **download URL expires** while the user has it open | The link stops working. Request a new one | Storage 403 |
| SP-10 | The **filename** contains unusual characters or a path | It is not used as the object name. The object is `{document_id}.pdf` | — |
| SP-11 | The PDF **is password-encrypted** | `pdf.js` cannot open it. This is detected in the browser and reported before upload | UI error |

---

## 9. Edge cases and "stupid" cases

### Edge cases

| # | Case | System behavior |
|---|---|---|
| EC-01 | 100-page, 30 MB PDF | Within the 50 MB limit on the Free plan. Upload is direct, so it does not hit the function's 4.5 MB limit |
| EC-02 | 200-page, 80 MB PDF | Exceeds the bucket limit on the Free plan. Respond with 413 and the exact limit. On Pro, the limit increases to 500 GB |
| EC-03 | One-page PDF | Valid. Chunking produces one chunk |
| EC-04 | PDF with 0 pages | The browser detects it: there is nothing to analyze. Reject it with a clear message |
| EC-05 | The hash is identical and the previous document was **deleted** | A new upload is allowed. Duplicate hashes are detected only among live documents |
| EC-06 | The browser loses connection midway through upload | The upload is canceled. A partial Storage object is not considered valid: the backend does not confirm it because the actual size does not match the declared size. A retry **may** rewrite the object because policy `020` allows it while the document is not archived (`file_path IS NULL`) |
| EC-07 | The same file uploaded by **two different people** | Both copies are allowed. Duplicate hashes are detected **per user**, not globally |
| EC-08 | The PDF has blank pages at the end | `pdf.js` counts them. Chunking may produce empty chunks, which are discarded during extraction |

### "Stupid" cases

| # | Case | System behavior |
|---|---|---|
| CE-01 | The name is `../../etc/passwd.pdf` | Stored as text metadata, with path characters removed. **Never** used as the object name |
| CE-02 | The name has 300 characters | Truncated to 255 for display |
| CE-03 | The client sends a `file_name` with control characters | Sanitized. The UI escapes it when rendering |
| CE-04 | The client tries to send `file_path` in the `POST` | Ignored. The backend generates the path, not the client |
| CE-05 | The client tries to send another person's `user_id` | Ignored. The user is taken from the token |
| CE-06 | A file with the `.pdf` extension that is actually a ZIP | The browser detects the **magic bytes** before upload and **does not upload** it. The backend never sees the file, so it cannot reject it; instead, it confirms against the Storage metadata |
| CE-07 | A valid PDF with metadata containing JavaScript code | Archived as-is. **The backend never serves it as HTML**: the download has `Content-Type: application/pdf` and `Content-Disposition: attachment` |
| CE-08 | Two simultaneous uploads of the same document | The second receives 409 due to the unique hash index |

---

## 10. Acceptance criteria

### CA-01: The file does not pass through the backend
**Given** the frontend code
**When** searching for the PDF upload
**Then** the native SDK uploads **directly to Supabase Storage**, not to an API endpoint
&nbsp;&nbsp;&nbsp;&nbsp;PASS — `frontend/src/services/documentUpload.spec.ts` verifies `storage.from('documents').upload()` with `upsert: true`; the API receives metadata only, never the PDF contents.

### CA-02: Type is validated by content
**Given** a file with the `.pdf` extension that is not a PDF
**When** it is selected
**Then** the browser detects its magic bytes and rejects it **before** upload
&nbsp;&nbsp;&nbsp;&nbsp;PASS — `frontend/src/services/documentUpload.spec.ts::rejects a PDF extension when the magic bytes do not match` rejects invalid magic bytes.

### CA-03: Size is validated before registration
**Given** a file larger than the limit
**When** the document is registered
**Then** respond with 413 and the limit, and **do not** create the document
&nbsp;&nbsp;&nbsp;&nbsp;PASS — `backend/tests/integration/test_documents.py::test_file_over_limit_is_rejected_before_registration`.

### CA-04: The hash is calculated in the browser
**Given** the frontend code
**When** calculating the hash
**Then** it uses the Web Crypto API with SHA-256, **not** an unreviewed JavaScript library
&nbsp;&nbsp;&nbsp;&nbsp;PASS — `frontend/src/services/documentUpload.spec.ts` verifies SHA-256 with Web Crypto and that the algorithm requested from `crypto.subtle.digest` is `SHA-256`.

### CA-05: Duplicates are detected
**Given** a document already uploaded by the same person with the same hash
**When** it is registered again
**Then** respond with 409 and a reference to the existing document
&nbsp;&nbsp;&nbsp;&nbsp;PASS — `backend/tests/integration/test_documents.py::test_duplicate_file_returns_reference_without_creating_another_document`.

### CA-06: The bucket is private
**Given** the `storage.objects` policies
**When** inspecting the bucket
**Then** `public = false`
**And** a read policy exists that requires organization membership
&nbsp;&nbsp;&nbsp;&nbsp;PASS — private `documents` bucket in migration `004_bucket_and_storage.sql`; read access restricted in migration `018_restrict_file_reads_by_permission.sql`.

### CA-07: The prefix encodes the scope
**Given** the path of an archived object
**When** inspecting it
**Then** it is `{organization_id}/{user_id}/{document_id}.pdf`
&nbsp;&nbsp;&nbsp;&nbsp;PASS — `backend/tests/integration/test_documents.py::test_document_is_archived_and_downloaded_as_attachment` verifies the prefix.

### CA-08: The download is temporary
**Given** a user with `files.download`
**When** requesting the download
**Then** they receive a signed URL with a 1-hour TTL
**And** they do **not** receive a public or permanent URL
&nbsp;&nbsp;&nbsp;&nbsp;PASS — `backend/tests/integration/test_documents.py::test_document_is_archived_and_downloaded_as_attachment` verifies TTL 3600.

### CA-09: No permission means no download
**Given** a user without `files.download`
**When** requesting a document they do not own
**Then** respond with 403
&nbsp;&nbsp;&nbsp;&nbsp;PASS — `backend/tests/integration/test_documents.py::test_direct_storage_requires_file_download_permission` verifies denial of direct read access; `test_api_does_not_return_download_without_file_download_permission` verifies the API returns 403.

### CA-10: An upload failure does not break the document
**Given** an upload fails because of a network error
**When** the user retries with a repaired PDF
**Then** the same pending document is retained, its metadata is updated, and the file is uploaded under the same document ID
**And** a document that is already archived or already has an analysis cannot be replaced
&nbsp;&nbsp;&nbsp;&nbsp;PASS — `frontend/src/views/NewDocumentView.spec.ts` verifies retry without duplicate registration; `frontend/src/services/documentUpload.spec.ts` verifies network retry and recovery after a lost confirmation; `backend/tests/integration/test_upload_retry.py::test_retry_rewrites_the_object_without_duplicating_the_document` and `test_archived_document_cannot_be_overwritten` verify Storage rewrite restrictions.

### CA-11: The client's filename is not the object name
**Given** a file named `../../etc/passwd.pdf`
**When** it is archived
**Then** the object is named `{document_id}.pdf`
&nbsp;&nbsp;&nbsp;&nbsp;PASS — `backend/tests/integration/test_documents.py::test_hostile_filename_is_sanitized_and_object_uses_document_id` verifies the UUID object name.

### CA-12: The PDF is served as a download, not a page
**Given** an uploaded file
**When** the signed URL is served
**Then** `Content-Type` is `application/pdf` and `Content-Disposition` is
`attachment`
**And** the URL is signed with the download option, not the inline-view option
&nbsp;&nbsp;&nbsp;&nbsp;PASS — `backend/tests/integration/test_documents.py::test_document_is_archived_and_downloaded_as_attachment` verifies PDF content type and attachment disposition.

HU-06 verification on 2026-12-02: 20 focused frontend tests passed. Backend document use-case
tests passed (16); all 14 local Supabase integration tests for registration, private Storage,
downloads, permissions, and upload retries passed. The tests ran against the existing local
stack; the database was not reset.
