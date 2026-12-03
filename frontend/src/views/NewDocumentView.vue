<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import InlineNotice from '@/components/InlineNotice.vue'
import { apiClient, errorFromResponse } from '@/api/client'
import Button from '@/components/Button.vue'
import Dialog from '@/components/Dialog.vue'
import {
  createDocument,
  DuplicateDocumentError,
  uploadAndConfirmFile,
  validateAndReadPdf,
} from '@/services/documentUpload'
import type { PdfMetadata } from '@/services/documentUpload'
import { useSessionStore } from '@/stores/session'

const router = useRouter()
const route = useRoute()
const session = useSessionStore()
const fileInput = ref<HTMLInputElement | null>(null)
const selectedFile = ref<File | null>(null)
const metadata = ref<PdfMetadata | null>(null)
const documentId = ref<string | null>(null)
const storagePath = ref<string | null>(null)
const retryUploadDocumentId = ref<string | null>(null)
const retryUploadStoragePath = ref<string | null>(null)
/** The document that already exists, when the hash turns out to be a duplicate (SP-03). */
const existingDocumentId = ref<string | null>(null)
const busy = ref(false)
const archived = ref(false)
const error = ref<string | null>(null)
const statusMessage = ref<string | null>(null)
const report = ref({
  service: '',
  serviceVersion: '',
  reportName: '',
  defaultOwnerName: '',
  defaultOwnerEmail: '',
  reportDate: '',
  expirationDate: '',
  sourceReportId: null as string | null,
})
const loadingSource = ref(false)
/** The phase of the operation in progress, to say what is happening. */
const phase = ref<'validating' | 'registering' | 'uploading' | null>(null)

/**
 * The document was registered, but its file was not.
 *
 * The record is not repeated: the retry uploads the file again to the same
 * path. That is why the screen says so and leaves the retry visible (CA-10).
 */
const REGISTERED_WITHOUT_FILE =
  'The document was registered, but its file could not be archived. You can retry the upload: no other document will be created.'

/** The document is registered and its file is not yet. */
const registeredWithoutFile = computed(
  () => documentId.value !== null && !archived.value,
)

const busyMessage = computed(() => {
  switch (phase.value) {
    case 'registering':
      return 'Registering the document…'
    case 'uploading':
      return 'Uploading the PDF directly to private storage…'
    case 'validating':
    default:
      return 'Validating the PDF in the browser…'
  }
})

const readableSize = computed(() => {
  if (!metadata.value) return ''
  return `${(metadata.value.sizeBytes / (1024 * 1024)).toFixed(2)} MB`
})

const metadataComplete = computed(() =>
  report.value.service.trim() !== ''
  && report.value.serviceVersion.trim() !== ''
  && report.value.reportName.trim() !== ''
  && report.value.defaultOwnerName.trim() !== ''
  && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(report.value.defaultOwnerEmail.trim()),
)

function nextVersion(version: string): string {
  const segments = version.split('.')
  const last = segments.at(-1) ?? ''
  if (!/^\d+$/.test(last)) return version
  segments[segments.length - 1] = String(Number(last) + 1)
  return segments.join('.')
}

onMounted(() => {
  const retryDocumentId = typeof route.query.retry_upload === 'string'
    ? route.query.retry_upload
    : null
  if (retryDocumentId) {
    void loadExistingDocumentForUpload(retryDocumentId)
    return
  }
  const sourceId = typeof route.query.clone === 'string' ? route.query.clone : null
  if (sourceId) void loadSourceReport(sourceId)
})

async function loadExistingDocumentForUpload(existingId: string): Promise<void> {
  loadingSource.value = true
  error.value = null
  try {
    const response = await apiClient.GET('/api/v1/documents/{document_id}', {
      params: { path: { document_id: existingId } },
    })
    if (!response.response.ok) throw errorFromResponse(response.error, response.response.status)
    const document = response.data?.data
    if (document == null) throw new Error('The existing document could not be loaded.')
    if (document.has_file) throw new Error('This document already has an archived PDF.')
    const userId = session.session?.user.id
    const organizationId = session.profile?.organization_id
    if (!userId || !organizationId) throw new Error('The document upload session could not be verified.')

    retryUploadDocumentId.value = existingId
    retryUploadStoragePath.value = `${organizationId}/${userId}/${existingId}.pdf`
    documentId.value = null
    storagePath.value = null
    report.value = {
      service: document.service ?? '',
      serviceVersion: document.service_version ?? '',
      reportName: document.evaluation_name ?? '',
      defaultOwnerName: document.default_owner_name ?? '',
      defaultOwnerEmail: document.default_owner_email ?? '',
      reportDate: document.report_date ?? '',
      expirationDate: document.due_date ?? '',
      sourceReportId: document.source_pentest_id ?? null,
    }
    statusMessage.value = 'This report is registered but has no archived PDF. Select the repaired PDF to retry archiving it under this report.'
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'The existing document could not be loaded.'
  } finally {
    loadingSource.value = false
  }
}

async function loadSourceReport(sourceId: string): Promise<void> {
  loadingSource.value = true
  try {
    const response = await apiClient.GET('/api/v1/documents/{document_id}', {
      params: { path: { document_id: sourceId } },
    })
    if (!response.response.ok) throw errorFromResponse(response.error, response.response.status)
    const source = response.data?.data
    if (!source) throw new Error('The source report could not be loaded.')
    report.value = {
      service: source.service ?? '',
      serviceVersion: nextVersion(source.service_version ?? ''),
      reportName: source.evaluation_name ?? '',
      defaultOwnerName: source.default_owner_name ?? '',
      defaultOwnerEmail: source.default_owner_email ?? '',
      reportDate: '',
      expirationDate: '',
      sourceReportId: sourceId,
    }
    statusMessage.value = 'A new report was started from the selected report. Findings are not copied.'
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'The source report could not be loaded.'
  } finally {
    loadingSource.value = false
  }
}

async function selectFile(event: Event): Promise<void> {
  const selected = (event.target as HTMLInputElement).files?.[0] ?? null
  selectedFile.value = selected
  metadata.value = null
  documentId.value = null
  storagePath.value = null
  existingDocumentId.value = null
  archived.value = false
  error.value = null
  statusMessage.value = null
  if (!selected) return

  busy.value = true
  phase.value = 'validating'
  try {
    metadata.value = await validateAndReadPdf(selected)
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'The file could not be validated.'
    selectedFile.value = null
  } finally {
    busy.value = false
    phase.value = null
    if (fileInput.value) fileInput.value.value = ''
  }
}

async function saveAndUpload(): Promise<void> {
  if (!selectedFile.value || !metadata.value || busy.value) return
  busy.value = true
  error.value = null
  statusMessage.value = null
  existingDocumentId.value = null
  try {
    if (retryUploadDocumentId.value !== null) {
      phase.value = 'registering'
      const verification = await apiClient.POST(
        '/api/v1/documents/{document_id}/verify-retry',
        {
          params: { path: { document_id: retryUploadDocumentId.value } },
          body: {
            sha256: metadata.value.sha256,
            file_name: metadata.value.name,
            total_pages: metadata.value.pages,
            size_bytes: metadata.value.sizeBytes,
            mime_type: 'application/pdf',
          },
        },
      )
      if (!verification.response.ok) {
        throw errorFromResponse(verification.error, verification.response.status)
      }
      if (verification.data?.data?.updated !== true) throw new Error('The pending report could not be prepared for upload.')
      documentId.value = retryUploadDocumentId.value
      storagePath.value = retryUploadStoragePath.value
    }

    if (documentId.value === null || storagePath.value === null) {
      // A retry refreshes the pending report metadata and reuses its registered ID.
      phase.value = 'registering'
      const registration = await createDocument(metadata.value, {
        service: report.value.service,
        serviceVersion: report.value.serviceVersion,
        reportName: report.value.reportName,
        defaultOwnerName: report.value.defaultOwnerName,
        defaultOwnerEmail: report.value.defaultOwnerEmail,
        reportDate: report.value.reportDate || null,
        expirationDate: report.value.expirationDate || null,
        sourceReportId: report.value.sourceReportId,
      })
      documentId.value = registration.documentId
      storagePath.value = registration.storagePath
    }

    phase.value = 'uploading'
    await uploadAndConfirmFile(documentId.value, storagePath.value, selectedFile.value)
    archived.value = true
    statusMessage.value = 'The PDF was archived privately.'
    await router.push({ name: 'document-analysis', params: { id: documentId.value } })
  } catch (failure) {
    error.value = failure instanceof Error ? failure.message : 'The PDF could not be archived.'
// A duplicate hash is not a dead end: the user can continue with the
// document that already exists (SP-03).
    if (failure instanceof DuplicateDocumentError) {
      existingDocumentId.value = failure.existingDocumentId
      if (
        failure.existingDocumentId === retryUploadDocumentId.value
        && retryUploadStoragePath.value !== null
        && selectedFile.value !== null
      ) {
        documentId.value = failure.existingDocumentId
        storagePath.value = retryUploadStoragePath.value
        statusMessage.value = 'The selected PDF matches this registered report. Retrying the archive.'
        try {
          phase.value = 'uploading'
          await uploadAndConfirmFile(documentId.value, storagePath.value, selectedFile.value)
          archived.value = true
          statusMessage.value = 'The PDF was archived privately.'
          await router.push({ name: 'document-analysis', params: { id: documentId.value } })
        } catch (uploadFailure) {
          error.value = uploadFailure instanceof Error
            ? uploadFailure.message
            : 'The PDF could not be archived.'
        }
      }
    }
  } finally {
    busy.value = false
    phase.value = null
  }
}

/** Continue with the document that already has the same content (SP-03). */
async function continueWithExistingDocument(): Promise<void> {
  if (existingDocumentId.value === null) return
  await router.push({
    name: 'document-details',
    params: { id: existingDocumentId.value },
  })
}
</script>

<template>
  <Dialog
    :open="true"
    title="New pentest / Upload report"
    width="wide"
    @close="router.push({ name: 'documents' })"
  >
    <div class="space-y-4">
      <p class="text-sm text-text-3">
        Add report details, then extract findings locally in this browser.
      </p>
      <div class="space-y-4">
        <div class="grid gap-4 sm:grid-cols-2">
          <label class="space-y-1 text-sm text-text"><span>Service *</span><input
            v-model="report.service"
            class="w-full border border-control-border bg-surface-2 p-2"
            placeholder="E.g. 360 Risk Control"
            maxlength="255"
            required
          ></label>
          <label class="space-y-1 text-sm text-text"><span>Service version *</span><input
            v-model="report.serviceVersion"
            class="w-full border border-control-border bg-surface-2 p-2"
            placeholder="E.g. 1.1 or 2.0"
            maxlength="100"
            required
          ></label>
          <label class="space-y-1 text-sm text-text"><span>Pentest / report name *</span><input
            v-model="report.reportName"
            class="w-full border border-control-border bg-surface-2 p-2"
            placeholder="E.g. Pentest September 2026"
            maxlength="255"
            required
          ></label>
          <label class="space-y-1 text-sm text-text"><span>Primary vulnerability owner *</span><input
            v-model="report.defaultOwnerName"
            class="w-full border border-control-border bg-surface-2 p-2"
            placeholder="Owner name"
            maxlength="255"
            required
          ></label>
          <label class="space-y-1 text-sm text-text"><span>Owner email *</span><input
            v-model="report.defaultOwnerEmail"
            class="w-full border border-control-border bg-surface-2 p-2"
            type="email"
            placeholder="name@example.com"
            maxlength="255"
            required
          ></label>
          <label class="space-y-1 text-sm text-text"><span>Report date</span><input
            v-model="report.reportDate"
            class="w-full border border-control-border bg-surface-2 p-2"
            type="date"
          ></label>
          <label class="space-y-1 text-sm text-text"><span>Expiration date</span><input
            v-model="report.expirationDate"
            class="w-full border border-control-border bg-surface-2 p-2"
            type="date"
          ></label>
        </div>
        <div
          class="border border-border bg-surface-2 p-3 text-sm text-text-2"
          role="note"
        >
          The owner is assigned as the initial owner of findings from this report and can be changed for each vulnerability. Analysis runs locally on this device; the PDF is archived in private storage.
        </div>
        <p class="text-sm text-text-2">
          Only digital PDF files up to 50 MB are accepted. The PDF content is never sent to the API.
        </p>
        <p class="text-sm text-text-2">
          The PDF is validated in this browser and uploaded directly to private storage.
        </p>
        <label
          class="block text-sm font-medium text-text"
          for="pdf-file"
        >
          PDF file
        </label>
        <input
          id="pdf-file"
          ref="fileInput"
          class="block w-full border border-control-border bg-surface-2 p-2 text-sm text-text focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
          type="file"
          accept="application/pdf,.pdf"
          :disabled="busy"
          aria-describedby="pdf-file-help"
          @change="selectFile"
        >
        <p
          id="pdf-file-help"
          class="text-xs text-text-3"
        >
          The PDF signature is verified, SHA-256 is computed and the pages are counted in the browser.
        </p>

        <InlineNotice
          v-if="error"
          :message="error"
          tone="error"
        />
        <InlineNotice
          v-if="registeredWithoutFile && !busy"
          :message="REGISTERED_WITHOUT_FILE"
          tone="warning"
        />
        <InlineNotice
          v-if="statusMessage"
          :message="statusMessage"
          tone="success"
        />
        <Button
          v-if="existingDocumentId"
          id="continue-existing-document"
          variant="secondary"
          @click="continueWithExistingDocument"
        >
          Continue with the existing document
        </Button>

        <dl
          v-if="metadata"
          class="grid gap-2 border border-border bg-surface-2 p-3 text-sm sm:grid-cols-3"
        >
          <div>
            <dt class="text-text-3">
              File name
            </dt>
            <dd class="break-all text-text">
              {{ metadata.name }}
            </dd>
          </div>
          <div>
            <dt class="text-text-3">
              Size
            </dt>
            <dd class="text-text">
              {{ readableSize }}
            </dd>
          </div>
          <div>
            <dt class="text-text-3">
              Pages
            </dt>
            <dd class="text-text">
              {{ metadata.pages }}
            </dd>
          </div>
        </dl>

        <div
          v-if="busy"
          class="space-y-2"
        >
          <p
            class="text-sm text-text-2"
            role="status"
          >
            {{ busyMessage }}
          </p>
        </div>

        <div class="flex flex-wrap gap-2">
          <Button
            id="save-upload-pdf"
            variant="primary"
            :disabled="!metadata || !metadataComplete || busy || archived || loadingSource"
            @click="saveAndUpload"
          >
            {{ archived ? 'Processing…' : documentId ? 'Retry upload' : 'Save and extract findings' }}
          </Button>
          <Button
            :disabled="busy"
            @click="router.push({ name: 'documents' })"
          >
            Cancel
          </Button>
        </div>
      </div>
    </div>
  </Dialog>
</template>
