import { getDocument, GlobalWorkerOptions } from 'pdfjs-dist'
import pdfWorker from 'pdfjs-dist/build/pdf.worker.min.mjs?url'

import { apiClient, errorFromResponse } from '@/api/client'
import type { components } from '@/api/types'
import { supabase } from '@/api/supabase'

GlobalWorkerOptions.workerSrc = pdfWorker

const MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024
const DOCUMENTS_BUCKET = 'documents'

/**
 * Upload attempts.
 *
 * Network failures are transient (SP-04): retry once before giving up. The
 * delay between attempts is short so the screen remains responsive.
 */
const UPLOAD_ATTEMPTS = 2
const UPLOAD_RETRY_DELAY_MS = 250

export type PdfMetadata = {
  name: string
  sizeBytes: number
  sha256: string
  pages: number
}

export type PentestMetadata = {
  service: string
  serviceVersion: string
  reportName: string
  defaultOwnerName: string
  defaultOwnerEmail: string
  reportDate: string | null
  expirationDate: string | null
  sourceReportId: string | null
}

export class FileValidationError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'FileValidationError'
  }
}

/**
 * The document already exists.
 *
 * The backend responds with 409 and the ID of the document with identical
 * content. The user decides whether to continue with that document or upload
 * another file (SP-03).
 */
export class DuplicateDocumentError extends Error {
  readonly existingDocumentId: string

  constructor(message: string, existingDocumentId: string) {
    super(message)
    this.name = 'DuplicateDocumentError'
    this.existingDocumentId = existingDocumentId
  }
}

export async function validateAndReadPdf(file: File): Promise<PdfMetadata> {
  if (file.size > MAX_FILE_SIZE_BYTES) {
    throw new FileValidationError('The file exceeds the 50 MB limit.')
  }
  if (file.size === 0) {
    throw new FileValidationError('The file is empty.')
  }

  const header = new Uint8Array(await file.slice(0, 5).arrayBuffer())
  if (new TextDecoder().decode(header) !== '%PDF-') {
    throw new FileValidationError('The file does not carry a valid PDF signature.')
  }

  const contents = await file.arrayBuffer()
  const hash = await crypto.subtle.digest('SHA-256', contents)
  const sha256 = [...new Uint8Array(hash)]
    .map((byte) => byte.toString(16).padStart(2, '0'))
    .join('')

  const task = getDocument({ data: new Uint8Array(contents) })
  try {
    const pdf = await task.promise
    if (pdf.numPages < 1) {
      throw new FileValidationError('The PDF has no pages to analyze.')
    }
    return {
      name: [...file.name.replace(/[\\/]+/g, '').replace(/\.{2,}/g, '')]
        .filter((character) => {
          const code = character.charCodeAt(0)
          return code >= 32 && code !== 127
        })
        .join('')
        .trim()
        .slice(0, 255) || 'document.pdf',
      sizeBytes: file.size,
      sha256,
      pages: pdf.numPages,
    }
  } catch (error) {
    if (error instanceof FileValidationError) throw error
    const errorName =
      typeof error === 'object' && error !== null && 'name' in error
        ? String(error.name)
        : ''
    if (errorName === 'PasswordException') {
      throw new FileValidationError('The PDF is password protected and cannot be processed.')
    }
    if (errorName === 'InvalidPDFException') {
      throw new FileValidationError('The file has a PDF signature, but its content is invalid or damaged.')
    }
    throw new FileValidationError(
      'The PDF could not be read in this browser. It may be damaged, or the PDF reader failed to start.',
    )
  } finally {
    await task.destroy()
  }
}

/**
 * The ID of the existing document, if returned by the API.
 *
 * A 409 for duplicate content includes `data.documento_existente_id` in the
 * error envelope.
 */
function existingDocumentIdFrom(error: unknown): string | null {
  if (typeof error !== 'object' || error === null) return null
  const data = (error as Record<string, unknown>)['data']
  if (typeof data !== 'object' || data === null) return null
  const id = (data as Record<string, unknown>)['documento_existente_id']
  return typeof id === 'string' && id !== '' ? id : null
}

export function createDocument(
  metadata: PdfMetadata,
  pentest: PentestMetadata,
): Promise<{
  documentId: string
  storagePath: string
}> {
  return (async () => {
    const response = await apiClient.POST('/api/v1/documents', {
      body: {
        file_name: metadata.name,
        sha256: metadata.sha256,
        total_pages: metadata.pages,
        size_bytes: metadata.sizeBytes,
        mime_type: 'application/pdf',
        service: pentest.service,
        service_version: pentest.serviceVersion,
        evaluation_name: pentest.reportName,
        default_owner_name: pentest.defaultOwnerName,
        default_owner_email: pentest.defaultOwnerEmail,
        ...(pentest.reportDate == null ? {} : { report_date: pentest.reportDate }),
        ...(pentest.expirationDate == null ? {} : { due_date: pentest.expirationDate }),
        source_pentest_id: pentest.sourceReportId,
      },
    })
    if (!response.response.ok) {
      const apiError = errorFromResponse(response.error, response.response.status)
      const existingId = existingDocumentIdFrom(response.error)
      if (existingId !== null && response.response.status === 409) {
        throw new DuplicateDocumentError(apiError.message, existingId)
      }
      throw apiError
    }
    const data = response.data?.data
    if (data == null) throw new Error('The API did not return the registered document.')
    return {
      documentId: data.document_id,
      storagePath: data.path,
    }
  })()
}

/** Wait briefly to give the network time without freezing the screen. */
function wait(milliseconds: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, milliseconds))
}

/**
 * Storage permission or policy denied the upload (SP-06).
 *
 * This is not a transient failure: retrying would fail again, so it bypasses
 * the automatic retry.
 */
class StorageUploadRejectedError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'StorageUploadRejectedError'
  }
}

class StorageConfigurationError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'StorageConfigurationError'
  }
}

/**
 * Upload the PDF directly to Storage.
 *
 * The API never receives the contents (CA-01): the native SDK attaches the
 * session JWT and Storage evaluates RLS.
 *
 * Retry once because network failures are transient (SP-04). The retry does
 * not register another document and does not go through the API.
 */
export async function uploadPdfDirectly(storagePath: string, file: File): Promise<void> {
  for (let attempt = 1; attempt <= UPLOAD_ATTEMPTS; attempt += 1) {
    try {
      const result = await supabase.storage.from(DOCUMENTS_BUCKET).upload(storagePath, file, {
        contentType: 'application/pdf',
        // The object path is always the same, so uploads overwrite the object.
        // A retry must replace a partial object or one Storage saved even if
        // the response was lost (EC-06).
        upsert: true,
      })
      if (result.error) {
        const status = result.error.status
        if (/bucket not found|no such bucket/i.test(result.error.message)) {
          throw new StorageConfigurationError(
            'The private documents storage bucket is not configured. Contact an administrator before retrying.',
          )
        }
        if (status === 401 || status === 403) {
          throw new StorageUploadRejectedError(
            'Storage rejected the upload: the permission or the Storage policy does not allow uploading this file.',
          )
        }
        throw new Error(`The PDF could not be uploaded to private storage: ${result.error.message}`)
      }
      return
    } catch (failure) {
      if (failure instanceof StorageUploadRejectedError || failure instanceof StorageConfigurationError) throw failure
      if (attempt === UPLOAD_ATTEMPTS) throw failure
      await wait(UPLOAD_RETRY_DELAY_MS)
    }
  }
}

export async function confirmArchivedFile(documentId: string): Promise<void> {
  const result = await apiClient.POST('/api/v1/documents/{document_id}/file', {
    params: { path: { document_id: documentId } },
  })
  if (!result.response.ok) {
    throw errorFromResponse(result.error, result.response.status)
  }
}

/**
 * Upload the file and confirm that it was archived.
 *
 * The object always uses the same path, so the upload overwrites it and a
 * retry does not fail because "the object already exists" (CA-10).
 *
 * If the upload fails, the Storage response may have been lost even though
 * the object was saved. Confirmation checks its existence, size, and MIME type
 * before treating it as archived.
 *
 * Automatic retries happen during the upload (`uploadPdfDirectly`): at most
 * two attempts are made per upload (SP-04).
 */
export async function uploadAndConfirmFile(
  documentId: string,
  storagePath: string,
  file: File,
  ): Promise<void> {
  try {
    await uploadPdfDirectly(storagePath, file)
  } catch (error) {
    try {
      await confirmArchivedFile(documentId)
      return
    } catch {
      throw error
    }
  }
  await confirmArchivedFile(documentId)
}

export type RegisteredDocument = components['schemas']['DocumentoRegistradoResource']
