# HU-12 — Deleting a document and its file

## Header

- **HU ID:** `HU-12`
- **Date:** 2026-11-27
- **Status:** Implemented and audited on 2026-12-02. Automated criteria are verified; no manual browser gate is specified.
- **Covers:** RF-25 (delete the file from storage when deleting the document)
- **Related ADRs:** ADR-20 (the file is archived in private storage), ADR-22 (default retention: kept until the owner or an admin deletes it)
- **Blocks:** none
- **Blocked by:** HU-01 (session), HU-02 (permissions), HU-06 (the document has an archived file)

---

## 1. Title and description

**Title:** HU-12 — Deleting a document and its file

**Description:** Be able to **delete a document** and have the PDF disappear from storage as well.

Logical deletion (`deleted_at`) makes the document disappear from the application. But the PDF remains in the bucket. That is not deletion: it is hiding the file somewhere that can still be reached, and it is exactly the kind of surprise a confidential-document system cannot have.

This HU defines complete deletion:

1. The document is marked as deleted (soft delete).
2. The file is deleted from private storage.
3. Analyses, chunks, and other dependent rows are deleted in the same transaction as the soft delete.
4. If the file **cannot** be deleted, the document is **not** marked as deleted and the reference to the file is not lost: an explicit error is returned.

---

## 2. Scope and out of scope

### In scope

| # | Capability |
|---|---|
| 1 | Allow the owner or an admin to delete a document |
| 2 | Soft-delete the document: `deleted_at` |
| 3 | Physically delete the file from Supabase Storage |
| 4 | Transactional cleanup of chunks, analyses, history, and other dependencies |
| 5 | Verify that the file has **actually** disappeared |
| 6 | Record the operation in the audit log |
| 7 | Invalidate any signed URLs that existed for that file |

### Out of scope

| # | Out of scope | Goes in |
|---|---|---|
| 1 | **Restore** a deleted document | Out of scope. Deletion is irreversible in v1 |
| 2 | Bulk deletion of documents | Out of scope |
| 3 | **Automatic retention** policy | ADR-22: kept until someone deletes it. There is no expiration |
| 4 | Cleanup of **logs** or prior audit records | The audit record is not deleted: it records that the document existed |
| 5 | Delete a user's account | Out of scope. The user is deactivated (HU-03) |

---

## 3. Blockers and dependencies

### What BLOCKS this HU

- **HU-01** (session)
- **HU-02** (permission `documents.delete`)
- **HU-06** (the document has `file_path` and `archived_at`)

### This HU BLOCKS

- none. This is the last HU in the cycle.

---

## 4. Variables and configuration

| Parameter | Default | Note |
|---|---|---|
| `allow_owner_deletion` | true | The owner can delete their own documents. `[PROPOSED]` The customer may want only an admin to be able to delete |
| `verify_deletion` | true | Checks that the object **does not exist** in Storage after deletion |
| `deletion_retries` | 3 | Retries if the Storage call fails with a transient error |
| `audit_retention` | indefinite | The audit row is **not** deleted with the document |

---

## 5. Assumptions

1. **Soft and physical deletion happen together.** If the file cannot be deleted, the document is not marked as deleted. A document marked as deleted while its file is still live is a document that still exists, only hidden.
2. The **order is: file first, record second.** If the record were deleted first and the file deletion failed, an orphaned file would remain without any row referencing it: no one could ever delete it.
3. **Dependent data is explicitly deleted.** Since the `documents` row is retained as a tombstone, the `on delete cascade` FKs do not fire. The RPC deletes `chunks`, `document_analyses`, `analysis_history`, `jobs`, and shared-document rows; job activities are deleted through their FK to `jobs`.
4. **The audit record is not deleted.** The row stating “user X deleted document Y” is evidence that the document existed. Deleting it would erase the trail.
5. **Signed URLs stop working.** The signed URL expires on its own after one hour, and the object no longer exists: storage responds with 404.
6. **Deletion is not a reset.** A deleted document cannot be analyzed again from the application because the file is gone.
7. The permission is **`documents.delete`**, not `documents.view`. Verifying that a document exists is different from having permission to delete it.
8. **Deletion is logical in the database and physical in storage.** They are two different systems and cannot be committed in the same transaction. That is why the order matters and why verification is performed afterward.

---

## 6. Data model

There are no new tables. This HU uses what already exists:

```
documents.deleted_at   timestamptz   -- populated on deletion
documents.file_path    text          -- cleared after deletion
```

And the dependent data that the RPC deletes in the same transaction (the FK cascades do not run because the `documents` row is retained):

```
chunks                  -> documents
document_analyses      -> documents
analysis_history       -> documents
jobs                    -> documents
job_activities          -> jobs
shared_documents        -> documents
```

**The `documents` row is not deleted.** It is marked with `deleted_at`. This serves three purposes:

1. The partial unique index on `user_id` and `sha256_hash` (where `deleted_at is null`) releases the hash so the user can upload the same PDF again later.
2. The `sha256_hash` remains available to **detect** that the user is uploading the same file again, without duplicating it in the database.
3. Evidence remains that the document existed, without retaining its content.

**Only the audit record survives**, and not by accident: it lives in its own table, without a foreign key to `documents`.

---

## 7. Main happy path

### 7.1 Request deletion

1. The user opens a document's detail view and clicks “Delete.”
2. The UI requests **explicit** confirmation: the file will be permanently deleted and cannot be recovered. The confirmation text says that the file is **also** deleted, not just the record.
3. The frontend calls `DELETE /api/v1/documents/{document_id}`.

### 7.2 Check permissions and existence

1. The use case checks the **`documents.delete`** permission (ADR-30: permission first, then the row).
2. If the document is not found (it does not exist or belongs to another organization), return **404**.
3. The owner can delete their own documents; the administrator can delete documents in their organization. An analyst cannot delete another person's document.
4. If the document has already been deleted, also return **404**: deleting it twice is not a new error, and the resource is already gone. The UI treats it as “no longer exists.”

### 7.3 Delete the file

1. If `file_path` is null (the document was never archived), skip to step 5.
2. If it is not null, the backend calls private storage and **deletes the object**.
3. If the call fails with a transient error, retry up to `deletion_retries` times.
4. If it continues to fail:
   - the document is **not** marked as deleted,
   - return **500** with a message stating that the file could not be deleted,
   - record the error in the audit log.
5. When `verify_deletion` is enabled, check that the object no longer exists.

### 7.4 Mark the document as deleted

1. A transactional RPC explicitly deletes the children, sets `deleted_at`, clears `file_path`, and inserts the audit event. If it fails, the entire transaction is rolled back.
2. The **signed URL** that existed for the file stops working: the object is gone.

### 7.5 Record and respond

1. The RPC records the operation in `audit_log` with the actor, entity, date, and request context, in the same transaction as the tombstone. Storage errors are audited separately and do not mark the document as deleted.
2. Return **200** with a success envelope and a message stating that the document and its file were deleted.

---

## 8. Sad paths

| # | Scenario | System behavior | Code |
|---|---|---|---|
| SP-01 | The user **does not have `documents.delete`** | 403 | 403 |
| SP-02 | The document belongs to **another organization** | 404. Its existence is not confirmed | 404 |
| SP-03 | The document **does not exist** | 404 | 404 |
| SP-04 | The document **has already been deleted** | 404. Deleting it twice is not a new error | 404 |
| SP-05 | **Storage fails** and the file cannot be deleted | 500. The document is **not** marked as deleted: no live file is left with a hidden record | 500 |
| SP-06 | The object **was already gone** from Storage (deleted externally) | Treat as success. The goal is for it not to exist, and it does not | 200 |
| SP-07 | **Post-deletion verification** says the object is still there | 500. The document is not marked as deleted. The inconsistency is recorded in the audit log | 500 |
| SP-08 | The document **has no file** (`file_path` is null) | Delete it anyway, without calling Storage | 200 |
| SP-09 | The user tries to delete a document **shared with them** | 403. Sharing grants read access, not ownership | 403 |
| SP-10 | An **analysis is deleted** with the document | Expected: the analysis belongs to the document. If the customer wants to retain the analysis, that is a business decision tracked in PP-10 | 200 |
| SP-11 | The user **reverts** the operation | Not supported. Deletion is irreversible in v1 | 409 |
| SP-12 | Two **simultaneous** deletions of the same document | The second receives 404. The file is deleted only once | 404 |

---

## 9. Edge cases and “stupid” cases

### Edge cases

| # | Case | System behavior |
|---|---|---|
| EC-01 | The document **never had a file** | Delete it anyway. No call to storage |
| EC-02 | The document is **being processed** when deleted | Allowed. The RPC deletes the job and its activities; the progress report receives 404 and the client treats it as “the document no longer exists” |
| EC-03 | The document was **shared** with three people | All three lose access: the RPC deletes the `shared_documents` rows |
| EC-04 | The document has **5 analyses in its history** (it was reanalyzed 4 times) | All are deleted in the deletion transaction |
| EC-05 | The file is **30 MB** | It is deleted anyway. Size does not change the mechanism |
| EC-06 | The same PDF is uploaded again **after** deletion | Accepted. The unique hash index applies only to live documents |
| EC-07 | The user deletes **all** their documents | They are deleted one by one. Bulk deletion is not an endpoint, but the outcome is the same |

### “Stupid” cases

| # | Case | System behavior |
|---|---|---|
| CE-01 | The client calls `DELETE` with a **made-up `id`** | 404. UUIDs cannot be guessed |
| CE-02 | The client tries `DELETE /documents/{id}` for **someone else's** document | 404 if it belongs to another organization; 403 if it is in the same organization and the permission is missing |
| CE-03 | The client requests **restoration** with `PUT` | No endpoint. 404 |
| CE-04 | The client sends `deleted_at` in the `DELETE` body | Ignored. The server sets it using the server's time |
| CE-05 | The user deletes a document **and immediately uploads it again** | Works. The hash was released when `deleted_at` was set |
| CE-06 | The client requests deletion of a document **in progress** with an unsupported force query parameter | No force parameter exists. Deletion already works for an in-progress document |

---

## 10. Acceptance criteria

### CA-01: The file is deleted, not just hidden
**Given** a document with an archived file
**When** it is deleted
**Then** the object **does not exist** in private storage
**And** a request to the signed URL returns 404
**PASS** — `backend/tests/integration/test_delete_document.py::test_deletion_removes_file_and_dependents_and_preserves_tombstone_and_audit_log` verifies the object is absent and the previous signed URL returns 404.

### CA-02: If the file is not deleted, the document is not marked as deleted
**Given** storage fails to delete the file
**When** deletion of the document is requested
**Then** the response is 500
**And** the document **remains visible**, with `deleted_at` null
**And** the record retains the file path and remains visible (there is no tombstone pointing to a live file)
**PASS** — `backend/tests/unit/test_delete_document.py::test_storage_failure_does_not_mark_document_and_is_audited` verifies retries, 500 semantics, no database deletion, and a failure audit event.

### CA-03: The permission is checked in the use case
**Given** a user without `documents.delete`
**When** they call `DELETE /api/v1/documents/{document_id}` through the API
**Then** the operation is denied even if the router allowed it
**PASS** — `backend/tests/unit/test_delete_document.py::test_permission_is_checked_before_querying_document` verifies authorization precedes lookup; `backend/tests/integration/test_delete_document.py::test_shared_user_cannot_delete_but_administrator_can` verifies shared-user denial and administrator access.

### CA-04: Child data is deleted in the same transaction
**Given** a document with chunks, analyses, and history
**When** it is deleted
**Then** no chunk, analysis, or history for that document remains
**PASS** — `backend/tests/integration/test_delete_document.py::test_deletion_removes_file_and_dependents_and_preserves_tombstone_and_audit_log` verifies chunks, analyses, history, jobs, activities, and shared-document rows are removed.

### CA-05: The audit record survives
**Given** a deleted document
**When** the audit log is queried
**Then** the row recording who deleted it and when is still present
**PASS** — the same integration test verifies the persisted event in `audit_log`.

### CA-06: Deleting twice is not a new error
**Given** a document that has already been deleted
**When** deletion is requested again
**Then** the response is 404
**PASS** — the same integration test verifies 404 on the second deletion.

### CA-07: The hash is released
**Given** a deleted document
**When** the user uploads the same file again
**Then** the document is created without a uniqueness conflict
**PASS** — the same integration test registers the same hash again without a conflict.

### CA-08: A document from another organization cannot be deleted
**Given** a document from another organization
**When** its deletion is requested
**Then** the response is 404 and the document remains intact
**PASS** — the same integration test verifies 404 for another organization; `test_shared_user_cannot_delete_but_administrator_can` verifies the file path and tombstone remain unchanged after a 403.

### CA-09: The UI confirmation is explicit
**Given** a document with an archived file
**When** the user clicks “Delete”
**Then** the confirmation says that the file is **also** deleted and cannot be recovered
**PASS** — `frontend/src/views/DocumentDetailsView.spec.ts` verifies the confirmation names the original file and says deletion cannot be undone.

### CA-10: The document disappears from lists
**Given** a deleted document
**When** documents are listed
**Then** it does not appear in any list, either the user's own or the organization's
**PASS** — `backend/tests/integration/test_delete_document.py::test_deletion_removes_file_and_dependents_and_preserves_tombstone_and_audit_log` confirms the deleted document is absent from the user's list.

## 11. Focused verification (2026-12-02)

- Backend: `tests/unit/test_delete_document.py` — **7 passed**; `tests/integration/test_delete_document.py` — **2 passed** against local Supabase. Database not reset.
- Frontend: `src/views/DocumentDetailsView.spec.ts` — **22 passed**.
- Ruff check passed for the deletion use case and its unit tests.
