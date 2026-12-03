import { flushPromises, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * The document upload screen (HU-06).
 *
 * This suite covers the decisions and content shown by the screen:
 *
 * - A failed upload leaves the retry action visible without registering a
 *   second document (CA-10).
 * - A duplicate error remains visible and offers a way to continue with the
 *   existing document (SP-03).
 *
 * The upload service is mocked here; this suite covers the screen flow, not
 * the Storage SDK.
 */
const servicio = vi.hoisted(() => ({
  validateAndReadPdf: vi.fn(),
  createDocument: vi.fn(),
  uploadAndConfirmFile: vi.fn(),
}))

vi.mock('pdfjs-dist', () => ({
  getDocument: vi.fn(),
  GlobalWorkerOptions: { workerSrc: '' },
}))
vi.mock('pdfjs-dist/build/pdf.worker.min.mjs?url', () => ({ default: '/pdf.worker.js' }))
vi.mock('@/api/client', () => ({
  apiClient: { GET: vi.fn(), POST: vi.fn() },
  errorFromResponse: vi.fn(),
}))
vi.mock('@/stores/session', () => ({
  useSessionStore: () => ({
    session: { user: { id: 'user-1' } },
    profile: { organization_id: 'organization-1' },
  }),
}))
vi.mock('@/api/supabase', () => ({
  supabase: { storage: { from: vi.fn() } },
}))

// Use the real duplicate error because the view checks it with `instanceof`.
vi.mock('@/services/documentUpload', async (importOriginal) => {
  const original = await importOriginal<typeof import('@/services/documentUpload')>()
  return {
    ...original,
    validateAndReadPdf: servicio.validateAndReadPdf,
    createDocument: servicio.createDocument,
    uploadAndConfirmFile: servicio.uploadAndConfirmFile,
  }
})

import { DuplicateDocumentError } from '@/services/documentUpload'
import { apiClient } from '@/api/client'
import NewDocumentView from '@/views/NewDocumentView.vue'

const PDF_METADATA = {
  name: 'report.pdf',
  sizeBytes: 2048,
  sha256: 'a'.repeat(64),
  pages: 3,
}

const UPLOAD_FAILURE = new Error(
  'The PDF could not be uploaded to storage. Check the connection and try again.',
)

async function montar(path = '/documents/new') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'home', component: { template: '<p>inicio</p>' } },
      {
        path: '/documents',
        name: 'documents',
        component: { template: '<p>documents</p>' },
      },
      {
        path: '/documents/new',
        name: 'new-document',
        component: NewDocumentView,
      },
      {
        path: '/documents/:id',
        name: 'document-details',
        component: { template: '<p>detail</p>' },
      },
      {
        path: '/documents/:id/analysis',
        name: 'document-analysis',
        component: { template: '<p>analysis</p>' },
      },
    ],
  })
  await router.push(path)
  await router.isReady()
  const wrapper = mount(NewDocumentView, { global: { plugins: [router] } })
  await flushPromises()
  return { wrapper, router }
}

/** Select a PDF in the file input. */
async function elegirArchivo(wrapper: VueWrapper): Promise<void> {
  const fields = wrapper.findAll('input:not([type="file"])')
  await fields[0]!.setValue('Example service')
  await fields[1]!.setValue('1.0')
  await fields[2]!.setValue('Example report')
  await fields[3]!.setValue('Test Owner')
  await fields[4]!.setValue('owner@example.com')
  const input = wrapper.find('#pdf-file')
  const file = new File([new Uint8Array([1])], 'report.pdf', {
    type: 'application/pdf',
  })
  Object.defineProperty(input.element, 'files', {
    value: [file],
    configurable: true,
  })
  await input.trigger('change')
  await flushPromises()
}

/** Click the screen's primary action. */
async function archivar(wrapper: VueWrapper): Promise<void> {
  await wrapper.find('#save-upload-pdf').trigger('click')
  await flushPromises()
}

describe('NewDocumentView', () => {
  beforeEach(() => {
    servicio.validateAndReadPdf.mockReset()
    servicio.createDocument.mockReset()
    servicio.uploadAndConfirmFile.mockReset()
    vi.mocked(apiClient.GET).mockReset()
    vi.mocked(apiClient.POST).mockReset()

    servicio.validateAndReadPdf.mockResolvedValue(PDF_METADATA)
    servicio.createDocument.mockResolvedValue({
      documentId: 'doc-1',
      storagePath: 'org/user/doc-1.pdf',
    })
    servicio.uploadAndConfirmFile.mockResolvedValue(undefined)
    vi.mocked(apiClient.POST).mockResolvedValue({
      response: { ok: true },
      data: { data: { updated: true } },
    } as never)
  })

  it('retries a failed upload without registering the document again', async () => {
    // CA-10: the upload fails because of a network error.
    servicio.uploadAndConfirmFile.mockRejectedValueOnce(UPLOAD_FAILURE)

    const { wrapper } = await montar()
    await elegirArchivo(wrapper)
    await archivar(wrapper)

    // The document was registered once.
    expect(servicio.createDocument).toHaveBeenCalledTimes(1)
    expect(servicio.uploadAndConfirmFile).toHaveBeenCalledTimes(1)
    // The screen explains the failure and keeps the retry action visible.
    expect(wrapper.text()).toContain('The document was registered')
    expect(wrapper.find('#save-upload-pdf').text()).toBe('Retry upload')
    // The upload error remains visible.
    expect(wrapper.find('[role="alert"]').text()).toContain('The PDF could not be uploaded to storage')

    await archivar(wrapper)

    // The retry uploads again without registering another document.
    expect(servicio.createDocument).toHaveBeenCalledTimes(1)
    expect(servicio.uploadAndConfirmFile).toHaveBeenCalledTimes(2)
    expect(wrapper.text()).toContain('The PDF was archived privately.')
    expect(wrapper.find('#save-upload-pdf').text()).toBe('Processing…')
  })

  it('updates a pending report and archives a repaired PDF without creating another document', async () => {
    vi.mocked(apiClient.GET).mockResolvedValue({
      response: { ok: true },
      data: { data: {
        document_id: 'doc-existing', has_file: false, service: 'Example service',
        service_version: '1.0', evaluation_name: 'Example report',
        default_owner_name: 'Test Owner', default_owner_email: 'owner@example.com',
        report_date: null, due_date: null, source_pentest_id: null,
      } },
    } as never)
    vi.mocked(apiClient.POST).mockResolvedValue({
      response: { ok: true },
      data: { data: { updated: true } },
    } as never)
    const { wrapper } = await montar('/documents/new?retry_upload=doc-existing')
    await elegirArchivo(wrapper)
    await archivar(wrapper)

    expect(servicio.createDocument).not.toHaveBeenCalled()
    expect(apiClient.POST).toHaveBeenCalledWith(
      '/api/v1/documents/{document_id}/verify-retry',
      expect.objectContaining({ body: expect.objectContaining({
        file_name: 'report.pdf', sha256: PDF_METADATA.sha256,
        total_pages: PDF_METADATA.pages, size_bytes: PDF_METADATA.sizeBytes,
      }) }),
    )
    expect(servicio.uploadAndConfirmFile).toHaveBeenCalledWith(
      'doc-existing', 'organization-1/user-1/doc-existing.pdf', expect.any(File),
    )
  })

  it('reuses the existing report after the API updates its pending PDF metadata', async () => {
    vi.mocked(apiClient.GET).mockResolvedValue({
      response: { ok: true },
      data: { data: {
        document_id: 'doc-existing', has_file: false, service: 'Example service',
        service_version: '1.0', evaluation_name: 'Example report',
        default_owner_name: 'Test Owner', default_owner_email: 'owner@example.com',
        report_date: null, due_date: null, source_pentest_id: null,
      } },
    } as never)
    const { wrapper, router } = await montar('/documents/new?retry_upload=doc-existing')
    await elegirArchivo(wrapper)
    await archivar(wrapper)

    expect(servicio.uploadAndConfirmFile).toHaveBeenCalledWith(
      'doc-existing', 'organization-1/user-1/doc-existing.pdf', expect.any(File),
    )
    expect(router.currentRoute.value.name).toBe('document-analysis')
  })

  it('keeps retry available after confirmation fails without registering another document', async () => {
    // The upload succeeds, but the server does not confirm the archive.
    servicio.uploadAndConfirmFile.mockRejectedValue(
      new Error('The API could not confirm the archived file.'),
    )

    const { wrapper } = await montar()
    await elegirArchivo(wrapper)
    await archivar(wrapper)

    expect(servicio.createDocument).toHaveBeenCalledTimes(1)
    expect(wrapper.text()).toContain('The document was registered')
    expect(wrapper.find('#save-upload-pdf').text()).toBe('Retry upload')
    expect(wrapper.find('[role="alert"]').text()).toContain('The API could not confirm the archived file.')

    await archivar(wrapper)

    // The retry uploads and confirms again without another registration.
    expect(servicio.createDocument).toHaveBeenCalledTimes(1)
    expect(servicio.uploadAndConfirmFile).toHaveBeenCalledTimes(2)
  })

  it('offers to continue with the existing document after a duplicate error', async () => {
    // SP-03: the same file is already registered by this user.
    servicio.createDocument.mockRejectedValue(
      new DuplicateDocumentError(
        'A document with the same content already exists',
        'existing-doc',
      ),
    )

    const { wrapper, router } = await montar()
    await elegirArchivo(wrapper)
    await archivar(wrapper)

    // The original error remains visible.
    expect(wrapper.find('[role="alert"]').text()).toContain(
      'A document with the same content already exists',
    )
    // The screen also offers to continue with the existing document.
    const continueButton = wrapper.find('#continue-existing-document')
    expect(continueButton.exists()).toBe(true)

    await continueButton.trigger('click')
    await flushPromises()

    expect(router.currentRoute.value.name).toBe('document-details')
    expect(router.currentRoute.value.params.id).toBe('existing-doc')
  })
})
