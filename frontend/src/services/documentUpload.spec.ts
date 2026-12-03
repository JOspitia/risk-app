import { beforeEach, describe, expect, it, vi } from 'vitest'

const { getDocument, upload, from } = vi.hoisted(() => {
  const upload = vi.fn()
  const from = vi.fn(() => ({ upload }))
  return { getDocument: vi.fn(), upload, from }
})

vi.mock('pdfjs-dist', () => ({
  getDocument,
  GlobalWorkerOptions: { workerSrc: '' },
}))

vi.mock('pdfjs-dist/build/pdf.worker.min.mjs?url', () => ({ default: '/pdf.worker.js' }))
vi.mock('@/api/client', () => ({
  apiClient: { POST: vi.fn() },
  errorFromResponse: vi.fn(),
}))
vi.mock('@/api/supabase', () => ({
  supabase: { storage: { from } },
}))

import { apiClient, errorFromResponse } from '@/api/client'
import {
  createDocument,
  DuplicateDocumentError,
  FileValidationError,
  uploadPdfDirectly,
  uploadAndConfirmFile,
  validateAndReadPdf,
} from '@/services/documentUpload'

function createMockFile(contents: Uint8Array, name = 'report.pdf'): File {
  const file = {
    name,
    size: contents.byteLength,
    slice: vi.fn(() => ({ arrayBuffer: async () => contents.slice(0, 5).buffer })),
    arrayBuffer: async () => contents.slice().buffer,
  }
  return file as unknown as File
}

function failedPdfTask(error: Error) {
  const promise = new Promise((_, reject) => setTimeout(() => reject(error), 0))
  // PDF.js may observe its promise internally before the test awaits it.
  void promise.catch(() => undefined)
  return { promise, destroy: vi.fn(async () => undefined) }
}

const PDF_METADATA = {
  name: 'report.pdf',
  sizeBytes: 10,
  sha256: 'a'.repeat(64),
  pages: 2,
}

const PENTEST = {
  service: 'Example service',
  serviceVersion: '1.0',
  reportName: 'Example report',
  defaultOwnerName: 'Test Owner',
  defaultOwnerEmail: 'owner@example.com',
  reportDate: null,
  expirationDate: null,
  sourceReportId: null,
}

describe('document upload', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    // Each test defines its own Storage stub behavior.
    upload.mockReset()
    vi.mocked(apiClient.POST).mockReset()
    vi.mocked(errorFromResponse).mockReset()
  })

  it('rejects files larger than 50 MB before reading them', async () => {
    const file = createMockFile(new Uint8Array(1))
    Object.defineProperty(file, 'size', { value: 50 * 1024 * 1024 + 1 })

    await expect(validateAndReadPdf(file)).rejects.toThrow('50 MB')
    expect(file.slice).not.toHaveBeenCalled()
  })

  it('rejects a PDF extension when the magic bytes do not match', async () => {
    await expect(validateAndReadPdf(createMockFile(new TextEncoder().encode('MZfake'))))
      .rejects.toBeInstanceOf(FileValidationError)
    expect(getDocument).not.toHaveBeenCalled()
  })

  it('identifies a password only when PDF.js returns PasswordException', async () => {
    getDocument.mockReturnValue(
      failedPdfTask(Object.assign(new Error('Password required'), { name: 'PasswordException' })),
    )

    await expect(validateAndReadPdf(createMockFile(new TextEncoder().encode('%PDF-test'))))
      .rejects.toThrow('password protected')
  })

  it('does not misreport PDF or worker errors as a password error', async () => {
    getDocument.mockReturnValue(
      failedPdfTask(Object.assign(new Error('Invalid PDF structure'), { name: 'InvalidPDFException' })),
    )

    await expect(validateAndReadPdf(createMockFile(new TextEncoder().encode('%PDF-test'))))
      .rejects.toThrow('content is invalid or damaged')

    getDocument.mockReturnValue(failedPdfTask(new Error('Worker failed to load')))
    await expect(validateAndReadPdf(createMockFile(new TextEncoder().encode('%PDF-test'))))
      .rejects.toThrow('the PDF reader failed to start')
  })

  it('calculates SHA-256 and counts pages with PDF.js in the browser', async () => {
    const contenido = new TextEncoder().encode('%PDF-test')
    const destroy = vi.fn(async () => undefined)
    getDocument.mockReturnValue({
      promise: Promise.resolve({ numPages: 4 }),
      destroy,
    })
    const digest = vi.fn(async () => new Uint8Array(32).buffer)
    vi.stubGlobal('crypto', {
      subtle: { digest },
    })

    const metadata = await validateAndReadPdf(createMockFile(contenido, 'report.pdf'))

    expect(metadata.sha256).toBe('0'.repeat(64))
    expect(metadata.pages).toBe(4)
    // Request the hash from the Web Crypto API using SHA-256 (CA-04).
    expect(digest).toHaveBeenCalledWith('SHA-256', expect.anything())
    const datosPdf = getDocument.mock.calls[0]?.[0] as { data: Uint8Array }
    expect([...datosPdf.data]).toEqual([...contenido])
    expect(destroy).toHaveBeenCalledOnce()
    vi.unstubAllGlobals()
  })

  it('registers only metadata with the API, never the PDF contents', async () => {
    vi.mocked(apiClient.POST).mockResolvedValue({
      response: { ok: true },
      data: {
        data: {
          document_id: 'doc-1',
          path: 'org/user/doc-1.pdf',
        },
      },
    } as never)

    const registration = await createDocument({
      name: 'report.pdf',
      sizeBytes: 10,
      sha256: 'a'.repeat(64),
      pages: 2,
    }, PENTEST)

    expect(registration.documentId).toBe('doc-1')
    expect(apiClient.POST).toHaveBeenCalledWith('/api/v1/documents', {
      body: {
        file_name: 'report.pdf',
        sha256: 'a'.repeat(64),
        total_pages: 2,
        size_bytes: 10,
        mime_type: 'application/pdf',
        service: 'Example service',
        service_version: '1.0',
        evaluation_name: 'Example report',
        default_owner_name: 'Test Owner',
        default_owner_email: 'owner@example.com',
        source_pentest_id: null,
      },
    })
  })

  it('includes the existing document ID in a duplicate 409 response', async () => {
    vi.mocked(apiClient.POST).mockResolvedValue({
      response: { ok: false, status: 409 },
      error: {
        message: 'A document with the same content already exists',
        data: { documento_existente_id: 'existing-doc' },
        errors: [
          {
            code: 'documento_duplicado',
            detail: 'A document with the same content already exists',
          },
        ],
      },
    } as never)
    vi.mocked(errorFromResponse).mockReturnValue({
      name: 'ApiError',
      message: 'A document with the same content already exists',
      detail: 'A document with the same content already exists',
      status: 409,
      code: 'documento_duplicado',
    } as never)

    const failure = await createDocument(PDF_METADATA, PENTEST).catch((error: unknown) => error)

    expect(failure).toBeInstanceOf(DuplicateDocumentError)
    expect((failure as DuplicateDocumentError).existingDocumentId).toBe('existing-doc')
  })

  it('uploads the PDF with the native Storage SDK under the session RLS policies', async () => {
    upload.mockResolvedValue({ data: { path: 'org/user/doc-1.pdf' }, error: null })
    const file = createMockFile(new Uint8Array([1]))

    await uploadPdfDirectly('org/user/doc-1.pdf', file)

    // The documents bucket is private (CA-06).
    expect(from).toHaveBeenCalledWith('documents')
    // The object path is stable, so uploads overwrite it: retries must be able
    // to replace an incomplete object.
    expect(upload).toHaveBeenCalledWith('org/user/doc-1.pdf', file, {
      contentType: 'application/pdf',
      upsert: true,
    })
  })

  it('retries an upload once after a network failure', async () => {
    upload
      .mockRejectedValueOnce(new Error('Network failure'))
      .mockResolvedValueOnce({ data: { path: 'org/user/doc-1.pdf' }, error: null })
    const file = createMockFile(new Uint8Array([1]))

    await uploadPdfDirectly('org/user/doc-1.pdf', file)

    expect(upload).toHaveBeenCalledTimes(2)
    // Neither upload attempt passes through the API (CA-01).
    expect(apiClient.POST).not.toHaveBeenCalled()
  })

  it('returns the final upload error after the retry also fails', async () => {
    upload.mockResolvedValue({ data: null, error: { message: 'Network failure' } })
    const file = createMockFile(new Uint8Array([1]))

    await expect(uploadPdfDirectly('org/user/doc-1.pdf', file)).rejects.toThrow(
      'The PDF could not be uploaded to private storage',
    )
    expect(upload).toHaveBeenCalledTimes(2)
  })

  it('does not retry when Storage rejects the upload for permission reasons', async () => {
    // SP-06: permission or Storage policy denies the upload. This is not
    // transient; retrying would fail again.
    upload.mockResolvedValue({ data: null, error: { message: 'Unauthorized', status: 403 } })
    const file = createMockFile(new Uint8Array([1]))

    const failure = await uploadPdfDirectly('org/user/doc-1.pdf', file).catch(
      (error: unknown) => error,
    )

    expect(failure).toBeInstanceOf(Error)
    const message = (failure as Error).message
    // The message describes a permission error, not a connection error.
    expect(message).toContain('Storage rejected the upload')
    expect(message).not.toContain('Check the connection and try again')
    // One attempt: this rejection does not trigger an automatic retry.
    expect(upload).toHaveBeenCalledTimes(1)
  })

  it('reports a missing storage bucket clearly without retrying', async () => {
    upload.mockResolvedValue({ data: null, error: { message: 'Bucket not found', status: 400 } })

    await expect(uploadPdfDirectly('org/user/doc-1.pdf', createMockFile(new Uint8Array([1]))))
      .rejects.toThrow('The private documents storage bucket is not configured')

    expect(upload).toHaveBeenCalledTimes(1)
  })

  it('uploads the file and confirms that it was archived', async () => {
    upload.mockResolvedValue({ data: { path: 'org/user/doc-1.pdf' }, error: null })
    vi.mocked(apiClient.POST).mockResolvedValue({ response: { ok: true } } as never)
    const file = createMockFile(new Uint8Array([1]))

    await uploadAndConfirmFile('doc-1', 'org/user/doc-1.pdf', file)

    expect(upload).toHaveBeenCalledTimes(1)
    expect(apiClient.POST).toHaveBeenCalledWith('/api/v1/documents/{document_id}/file', {
      params: { path: { document_id: 'doc-1' } },
    })
  })

  it('recovers an object that was saved when the upload response was lost', async () => {
    // The Storage response was lost, but the object was saved.
    upload.mockRejectedValue(new Error('Network failure'))
    vi.mocked(apiClient.POST).mockResolvedValue({ response: { ok: true } } as never)

    await uploadAndConfirmFile('doc-1', 'org/user/doc-1.pdf', createMockFile(new Uint8Array([1])))

    expect(upload).toHaveBeenCalledTimes(2)
    expect(apiClient.POST).toHaveBeenCalledTimes(1)
  })

  it('returns the upload error when both upload and confirmation fail', async () => {
    upload.mockRejectedValue(new Error('Network failure'))
    vi.mocked(apiClient.POST).mockResolvedValue({ response: { ok: false, status: 500 } } as never)
    vi.mocked(errorFromResponse).mockReturnValue({
      name: 'ApiError',
      message: 'The API could not confirm the archived file.',
      detail: 'The API could not confirm the archived file.',
      status: 500,
      code: 'unexpected_error',
    } as never)

    await expect(
      uploadAndConfirmFile('doc-1', 'org/user/doc-1.pdf', createMockFile(new Uint8Array([1]))),
    ).rejects.toThrow('Network failure')
  })
})
