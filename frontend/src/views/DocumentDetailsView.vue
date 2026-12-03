<script setup lang="ts">
/**
 * Document details (HU-09).
 *
 * The screen is `/documents/:id`. It shows the document with its status, its
 * result (the executive summary, the risks and the summaries per block) and
 * the download button.
 *
 * **The analysis may not exist yet** (CA-11): a document in progress or in
 * error answers 404 on the analysis endpoint. The screen then shows the
 * document status and its progress: **never an empty analysis**.
 *
 * **The download goes through a signed URL** (CA-07): the backend generates a
 * one-hour URL and the browser opens that URL. If the storage answers 400 or
 * 403, the link expired and the screen asks for a new one (SP-10).
 *
 * **The bucket path is neither requested nor shown** (CA-14): the DTO does
 * not carry it and this screen does not look for it.
 *
 * What belongs to HU-07 is the **entry to the analysis**: the button leads to
 * the screen that runs the pipeline in the browser. And what belongs to
 * HU-10 is the **reanalyze entry point**: the action is offered **only** when
 * the template changed since the previous analysis and the person has the
 * analyze permission (CA-04). Without both conditions, the action does not
 * appear.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { apiClient, ApiError, errorFromResponse } from '@/api/client'
import InlineNotice from '@/components/InlineNotice.vue'
import ProgressBar from '@/components/ProgressBar.vue'
import Button from '@/components/Button.vue'
import Loading from '@/components/Loading.vue'
import Dialog from '@/components/Dialog.vue'
import EmptyState from '@/components/EmptyState.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import Panel from '@/components/Panel.vue'
import { enqueueDocument } from '@/services/analysisQueue'
import type { components } from '@/api/types'
import { confidenceLabel } from '@/shared/confidence'
import { humanizeKey, statusLabel } from '@/shared/labels'
import { evaluateReanalysis, type ReanalysisStatus } from '@/services/reanalysis'
import { usePermissionsStore } from '@/stores/permissions'

/**
 * The document: what the detail screen shows about the file and its status.
 *
 * The backend DTO does not expose the bucket path (CA-14), and this screen
 * does not look for it.
 */
type DocumentDetail = components['schemas']['DocumentDetailResource']

/**
 * A risk of the analysis, with the fields the screen shows.
 *
 * The backend sends them as `list[dict]`: the shape is the pipeline's
 * (`docs/ANALYSIS-RESULT-CONTRACT.md`), not the API DTO's. That is why the
 * fields are read with a check: what does not arrive with the expected shape
 * is not shown, and the screen does not break.
 */
type Risk = {
  key: string
  title: string
  description: string
  data: Record<string, unknown>
  evidence: { pages: number[]; quote: string }
  confidence: string
}

/** The summary of a block (HU-09, section 6). */
type Summary = {
  index: number
  pages: string
  summary: string
}

/** The analysis of the document (HU-09, section 6). */
type Analysis = {
  document_id: string
  total_chunks: number
  executive_summary?: string | null
  risks: Risk[]
  summaries: Summary[]
  template_version?: number | null
}

/**
 * A block of the analysis (HU-09, section 6).
 *
 * The page range of a block is not carried: it says how the pipeline split the
 * document, which no decision needs (section 2 of
 * `docs/FRONTEND-ARCHITECTURE.md`, ADR-79). The pages a reader needs are the
 * evidence pages of each finding. The index identifies the row and is not
 * drawn either.
 */
type Block = {
  index: number
  summary: string
  data: Record<string, unknown>[]
}

const route = useRoute()
const router = useRouter()
const permissions = usePermissionsStore()

/** The document that is shown. */
const documentDetail = ref<DocumentDetail | null>(null)
/** The screen is requesting the document. */
const loading = ref(true)
/** The message of the API, if the document query failed. */
const error = ref<string | null>(null)

/** The analysis of the document, if it already exists. */
const analysis = ref<Analysis | null>(null)
/** The screen is requesting the analysis. */
const loadingAnalysis = ref(true)
/** The message of the API, if the analysis query failed. */
const analysisError = ref<string | null>(null)
/** The analysis does not exist yet: 404, not an empty analysis (CA-11). */
const analysisMissing = ref(false)
/** The page of blocks currently visible. */
const blocks = ref<Block[]>([])
const loadingBlocks = ref(false)
const blocksError = ref<string | null>(null)
const blocksPage = ref(1)
const totalBlocks = ref(0)
const blocksPageSize = 20

/**
 * The job progress, when the document is being processed (CA-10).
 *
 * It comes with the detail: the last job of the document.
 */
const jobProgress = computed(() => documentDetail.value?.job ?? null)

/** The download link is being generated. */
const downloading = ref(false)
/** The message of the API, if the download failed. */
const downloadError = ref<string | null>(null)
/** The notice of the last download. */
const downloadNotice = ref<string | null>(null)
const deleteDialogOpen = ref(false)
const deleting = ref(false)
const deleteError = ref<string | null>(null)

/** The document that is shown: the path says it. */
const documentId = computed(() => {
  const value = route.params['id']
  if (Array.isArray(value)) return value[0] ?? ''
  return value ?? ''
})

/**
 * Reanalysis status.
 *
 * It is a read-only query: the API says whether the document can be
 * reanalyzed and why not. The action is offered with that response (CA-04),
 * without depending on the results query.
 */
const reanalysisStatus = ref<ReanalysisStatus | null>(null)

/** Reads whether the document can be reanalyzed with the current template. */
async function readReanalysisStatus(): Promise<void> {
  try {
    const response = await apiClient.GET('/api/v1/documents/{document_id}/reanalyze', {
      params: { path: { document_id: documentId.value } },
    })
    if (!response.response.ok) {
      throw errorFromResponse(response.error, response.response.status)
    }
    reanalysisStatus.value = evaluateReanalysis(response.data?.data)
  } catch {
// If the status cannot be checked, do not offer the action: missing
// permissions are denied (AGENTS.md rule 2.2).
    reanalysisStatus.value = { canReanalyze: false, message: null }
  }
}

onMounted(() => {
  void permissions.load()
  void load()
})

// This component can display another document: reload everything when the
// route ID changes.
watch(documentId, () => {
  void load()
})

/** The text of any failure, for the person who reads it. */
function messageOf(failure: unknown, fallback: string): string {
  return failure instanceof Error ? failure.message : fallback
}

/** Loads the document and its analysis. */
async function load(): Promise<void> {
  await loadDocument()
  await loadAnalysis()
  await readReanalysisStatus()
}

/** Requests the document. */
async function loadDocument(): Promise<void> {
  loading.value = true
  error.value = null
  try {
    const response = await apiClient.GET('/api/v1/documents/{document_id}', {
      params: { path: { document_id: documentId.value } },
    })
    if (!response.response.ok) {
      throw errorFromResponse(response.error, response.response.status)
    }
    // The API payload is used as it is: the canonical English names.
    const data = response.data?.data
    documentDetail.value = data ?? null
  } catch (failure) {
    documentDetail.value = null
    error.value = messageOf(
      failure,
      'Could not load the document. Check your connection and try again.',
    )
  } finally {
    loading.value = false
  }
}

/**
 * Requests the analysis.
 *
 * A 404 means that the analysis does not exist yet (document in progress or
 * in error): it is not a screen failure and **no empty analysis is
 * invented** (CA-11).
 */
async function loadAnalysis(): Promise<void> {
  loadingAnalysis.value = true
  analysisError.value = null
  analysisMissing.value = false
  blocksPage.value = 1
  totalBlocks.value = 0
  blocks.value = []
  blocksError.value = null
  try {
    const response = await apiClient.GET('/api/v1/documents/{document_id}/analysis', {
      params: { path: { document_id: documentId.value } },
    })
    if (response.response.status === 404) {
      analysis.value = null
      analysisMissing.value = true
      return
    }
    if (!response.response.ok) {
      throw errorFromResponse(response.error, response.response.status)
    }
    const data = response.data?.data
    if (data === null || data === undefined) {
      analysis.value = null
      return
    }
    const risks = data.risks ?? []
    analysis.value = {
      document_id: data.document_id,
      total_chunks: data.total_chunks,
      ...(data.executive_summary === undefined ? {} : { executive_summary: data.executive_summary }),
      ...(data.template_version === undefined ? {} : { template_version: data.template_version }),
      risks: risks.flatMap((risk) => {
        const normalized = normalizeRisk(risk)
        return normalized === null ? [] : [normalized]
      }),
      summaries: (data.summaries ?? []).map((summary) => ({
        index: summary.index,
        pages: summary.pages,
        summary: summary.summary,
      })),
    }
    await loadBlocks()
  } catch (failure) {
    analysis.value = null
    analysisError.value = messageOf(
      failure,
      'Could not load the analysis. Check your connection and try again.',
    )
  } finally {
    loadingAnalysis.value = false
  }
}

/**
 * Turns a risk from the JSONB into the shape the screen consumes.
 *
 * The fields are the canonical API names; what does not arrive with the
 * expected shape is not shown.
 */
function normalizeRisk(value: unknown): Risk | null {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) return null
  const risk = value as Record<string, unknown>
  const evidence = risk['evidence']
  if (typeof evidence !== 'object' || evidence === null || Array.isArray(evidence)) return null
  const evidenceObject = evidence as Record<string, unknown>
  const pages = evidenceObject['pages']
  const confidence = risk['confidence']
  const key = risk['key']
  const title = risk['title']
  const description = risk['description']
  if (
    typeof key !== 'string' ||
    typeof title !== 'string' ||
    typeof description !== 'string' ||
    (typeof confidence !== 'string' && confidence !== null) ||
    !Array.isArray(pages) ||
    !pages.every((page) => typeof page === 'number')
  ) {
    return null
  }
  const data = risk['data']
  return {
    key: key,
    title,
    description,
    data: typeof data === 'object' && data !== null && !Array.isArray(data)
      ? data as Record<string, unknown>
      : {},
    evidence: {
      pages: pages as number[],
      quote: typeof evidenceObject['quote'] === 'string' ? evidenceObject['quote'] : '',
    },
    confidence: typeof confidence === 'string' ? confidence : '',
  }
}

/** Requests a page of blocks with the data that originated each risk. */
async function loadBlocks(): Promise<void> {
  loadingBlocks.value = true
  blocksError.value = null
  try {
    const response = await apiClient.GET('/api/v1/documents/{document_id}/chunks', {
      params: {
        path: { document_id: documentId.value },
        query: { page: blocksPage.value, size: blocksPageSize },
      },
    })
    if (!response.response.ok) {
      throw errorFromResponse(response.error, response.response.status)
    }
    const page = response.data
    blocks.value = (page?.data?.chunks ?? []).map((block) => ({
      index: block.index,
      summary: block.summary,
      data: block.data ?? [],
    }))
    totalBlocks.value = page?.total ?? 0
  } catch (failure) {
    blocks.value = []
    blocksError.value = messageOf(
      failure,
      'Could not load the analysis blocks.',
    )
  } finally {
    loadingBlocks.value = false
  }
}

function changeBlocksPage(delta: number): void {
  blocksPage.value = Math.max(1, blocksPage.value + delta)
  void loadBlocks()
}

const totalBlocksPages = computed(() =>
  totalBlocks.value === 0 ? 0 : Math.ceil(totalBlocks.value / blocksPageSize),
)

/**
 * Requests the download link.
 *
 * The signed URL lasts one hour (CA-07). The PDF does not go through the
 * backend: the browser downloads it directly from the private storage.
 */
async function requestLink(): Promise<{ url: string; expiresIn: number } | null> {
  const response = await apiClient.GET('/api/v1/documents/{document_id}/download', {
    params: { path: { document_id: documentId.value } },
  })
  if (!response.response.ok) {
    throw errorFromResponse(response.error, response.response.status)
  }
  const data = response.data?.data
  if (data === null || data === undefined) {
    return null
  }
  return { url: data.signed_url, expiresIn: data.expires_in }
}

/** Opens the link in a new tab. */
function openLink(url: string): void {
  window.open(url, '_blank', 'noopener')
}

/** Opens the PDF in the browser viewer, dropping the forced download mode. */
function openPreview(url: string): void {
  const previewUrl = new URL(url)
  previewUrl.searchParams.delete('download')
  window.open(previewUrl.toString(), '_blank', 'noopener')
}

/** Opens a temporary preview without starting the local download of the PDF. */
async function preview(): Promise<void> {
  downloading.value = true
  downloadError.value = null
  downloadNotice.value = null
  try {
    const link = await requestLink()
    if (link === null) {
      downloadError.value = 'Could not create a preview link for this document.'
      return
    }
    openPreview(link.url)
  } catch (failure) {
    downloadError.value = messageOf(
      failure,
      'Could not open the preview. Check your connection and try again.',
    )
  } finally {
    downloading.value = false
  }
}

/**
 * Downloads the original file.
 *
 * If the storage answers 400 or 403, the link expired (SP-10): a new one is
 * requested and that one is opened.
 */
async function download(): Promise<void> {
  downloading.value = true
  downloadError.value = null
  downloadNotice.value = null
  try {
    const link = await requestLink()
    if (link === null) {
      downloadError.value = 'Could not create a download link.'
      return
    }
    openLink(link.url)
  } catch (failure) {
    const status = failure instanceof ApiError ? failure.status : 0
    if (status === 400 || status === 403) {
      try {
        const renewed = await requestLink()
        if (renewed !== null) {
          openLink(renewed.url)
          downloadNotice.value = 'The previous link expired; a new one has been generated.'
          return
        }
      } catch (secondFailure) {
        downloadError.value = messageOf(
          secondFailure,
          'Could not create a download link. Check your connection and try again.',
        )
        return
      }
    }
    downloadError.value = messageOf(
      failure,
      'Could not create a download link. Check your connection and try again.',
    )
  } finally {
    downloading.value = false
  }
}

/** Starts the analysis of the document (HU-07). */
function analyze(): void {
  void router.push({ name: 'document-analysis', params: { id: documentId.value } })
}

/** Start reanalysis with the current template (HU-10). */
function reanalyze(): void {
  void router.push({ name: 'document-reanalysis', params: { id: documentId.value } })
}

/** Queues the document for the local analysis (HU-08). */
function queueAnalysis(): void {
  const queue = enqueueDocument(documentId.value)
  if (queue[0] === documentId.value) analyze()
}

/** Opens the explicit confirmation of the irreversible deletion (HU-12, CA-09). */
function askDeleteConfirmation(): void {
  deleteError.value = null
  deleteDialogOpen.value = true
}

/** Deletes the document and its file; when it is done it returns to the listing. */
async function deleteDocument(): Promise<void> {
  deleting.value = true
  deleteError.value = null
  try {
    const response = await apiClient.DELETE('/api/v1/documents/{document_id}', {
      params: { path: { document_id: documentId.value } },
    })
    if (!response.response.ok) {
      throw errorFromResponse(response.error, response.response.status)
    }
    deleteDialogOpen.value = false
    await router.push({ name: 'documents' })
  } catch (failure) {
    deleteError.value = messageOf(
      failure,
      'Could not delete the document. The file and record have not changed.',
    )
  } finally {
    deleting.value = false
  }
}

/** The tone of the status badge. */
function statusTone(
  status: string,
): 'success' | 'warning' | 'error' | 'info' | 'neutral' {
  switch (status) {
    case 'completed':
      return 'success'
    case 'error':
      return 'error'
    case 'interrupted':
    case 'queued':
      return 'warning'
    case 'in_progress':
      return 'info'
    default:
      return 'neutral'
  }
}

/** Returns the badge tone for a risk's confidence level. */
function confidenceTone(confidence: string): 'success' | 'warning' | 'neutral' {
  if (confidence === 'high') return 'success'
  if (confidence === 'medium') return 'warning'
  return 'neutral'
}

/**
 * A field of a reading surface: a readable label and its value.
 *
 * The label is the stored key humanized, never the key as the system stores it
 * (section 14 of `docs/FRONTEND-ARCHITECTURE.md`).
 */
type Field = { label: string; text: string }

/**
 * The readable text of a value in a labeled field list.
 *
 * A null or empty value becomes an em dash, because an empty cell says nothing;
 * a list is joined with commas; a nested record keeps its own labels instead of
 * being dumped as a payload (section 14, ADR-79).
 */
function fieldText(value: unknown): string {
  if (value === null || value === undefined) return '—'
  if (Array.isArray(value)) {
    const items = value.map((item) => fieldText(item)).filter((item) => item !== '—')
    return items.length === 0 ? '—' : items.join(', ')
  }
  if (typeof value === 'object') {
    const pairs = Object.entries(value as Record<string, unknown>).map(
      ([key, item]) => `${humanizeKey(key)}: ${fieldText(item)}`,
    )
    return pairs.length === 0 ? '—' : pairs.join(', ')
  }
  if (typeof value === 'string') return value.trim() === '' ? '—' : value
  return String(value)
}

/**
 * The labeled fields of an extracted record, in the order it declares them.
 *
 * The fields are customer-defined (PP-13), so no catalog of names is invented
 * for them: each key is humanized.
 */
function fieldsOf(record: Record<string, unknown>): Field[] {
  return Object.entries(record).map(([key, value]) => ({
    label: humanizeKey(key),
    text: fieldText(value),
  }))
}

/** The date of a timestamped value. */
function formatDate(iso: string | null): string {
  if (iso === null || iso === '') return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return '—'
  return date.toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' })
}

/** The time the job has been running. */
function formatDuration(milliseconds: number | null): string {
  if (milliseconds === null) return '—'
  const seconds = Math.floor(milliseconds / 1000)
  const minutes = String(Math.floor(seconds / 60)).padStart(2, '0')
  const remainder = String(seconds % 60).padStart(2, '0')
  return `${minutes}:${remainder}`
}

/** Analysis is possible: there is permission and the document is not completed. */
const canAnalyze = computed(
  () =>
    permissions.has('documents.analyze') &&
    documentDetail.value !== null &&
    documentDetail.value.has_file &&
    documentDetail.value.status !== 'completed',
)

/** Download is possible: the permission requires it (CA-08). */
const canDownload = computed(() => permissions.has('files.download'))

/** The permission is validated again in the use case; here it only hides the action. */
const canDelete = computed(
  () => documentDetail.value !== null && permissions.has('documents.delete'),
)

/**
 * Reanalysis is possible: the API says so and the person has the permission
 * (CA-04).
 *
 * They are the two conditions: without permission the action is not offered,
 * and if the template did not change since the previous analysis there is
 * nothing to reanalyze.
 */
const canReanalyze = computed(
  () => reanalysisStatus.value?.canReanalyze === true && permissions.has('documents.analyze') && documentDetail.value?.has_file === true,
)

/**
 * The message of the screen without analysis.
 *
 * It depends on the document status: a document in progress will have an
 * analysis, and one in error will never have it.
 */
const messageWithoutAnalysis = computed(() => {
  const status = documentDetail.value?.status
  if (status === 'in_progress') {
    return 'Analysis is in progress. The executive summary and findings will appear here when it is complete.'
  }
  if (status === 'error') {
    return 'The document analysis failed. There are no results to display.'
  }
  return 'There is no analysis for this document yet.'
})

/** The title of the result section. */
const resultTitle = computed(() =>
  analysisMissing.value ? 'No analysis yet' : 'Analysis results',
)
</script>

<template>
  <div class="space-y-6">
    <header class="flex flex-wrap items-start justify-between gap-4 border-b border-border pb-4">
      <!--
        A file name has no spaces: without `min-w-0` and `break-words` the title
        pushes the header wider than the screen at 360 px (ADR-81).
      -->
      <div class="min-w-0">
        <h1 class="text-xl font-semibold break-words text-text">
          {{ documentDetail?.file_name ?? 'Document' }}
        </h1>
        <p class="mt-1 text-sm text-text-3">
          Analysis status and results.
        </p>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <Button
          v-if="canDownload"
          id="preview-document"
          variant="secondary"
          :disabled="downloading"
          @click="preview"
        >
          {{ downloading ? 'Preparing...' : 'Preview' }}
        </Button>
        <Button
          v-if="canDownload"
          id="download-document"
          variant="secondary"
          :disabled="downloading"
          @click="download"
        >
          {{ downloading ? 'Preparing...' : 'Download original' }}
        </Button>
        <Button
          v-if="canAnalyze"
          id="analyze-from-detail"
          variant="primary"
          @click="analyze"
        >
          Analyze document
        </Button>
        <Button
          v-if="canAnalyze"
          id="queue-analysis"
          variant="secondary"
          @click="queueAnalysis"
        >
          Queue analysis
        </Button>
        <Button
          v-if="canReanalyze"
          id="reanalyze-from-detail"
          variant="secondary"
          @click="reanalyze"
        >
          Reanalyze with the current template
        </Button>
        <Button
          v-if="canDelete"
          id="delete-document"
          variant="danger"
          @click="askDeleteConfirmation"
        >
          Delete document
        </Button>
      </div>
    </header>

    <InlineNotice
      v-if="documentDetail !== null && !documentDetail.has_file"
      tone="warning"
      message="This report is registered, but its PDF is not archived. Return to Documents and choose Retry PDF upload before analyzing it."
    />

    <InlineNotice
      v-if="deleteError !== null"
      class="mt-6"
      :message="deleteError"
    />

    <Dialog
      :open="deleteDialogOpen"
      title="Delete document"
      @close="deleteDialogOpen = false"
    >
      <p class="text-sm text-text-2">
        This document and its original file will be permanently deleted from storage.
        This action cannot be undone.
      </p>
      <template #actions>
        <Button
          variant="secondary"
          :disabled="deleting"
          @click="deleteDialogOpen = false"
        >
          Cancel
        </Button>
        <Button
          id="confirm-delete-document"
          variant="danger"
          :disabled="deleting"
          @click="deleteDocument"
        >
          {{ deleting ? 'Deleting...' : 'Delete permanently' }}
        </Button>
      </template>
    </Dialog>

    <InlineNotice
      v-if="error !== null"
      class="mt-6"
      :message="error"
    />

    <InlineNotice
      v-if="downloadNotice !== null"
      class="mt-6"
      :message="downloadNotice"
      tone="warning"
    />

    <InlineNotice
      v-if="downloadError !== null"
      class="mt-6"
      :message="downloadError"
    />

    <Loading
      v-if="loading"
      class="mt-6"
    />

    <template v-else-if="error === null">
      <Panel title="Document">
        <dl class="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <dt class="text-xs uppercase tracking-wide text-text-3">
              Status
            </dt>
            <dd class="mt-1">
              <StatusBadge
                :text="statusLabel(documentDetail?.status ?? '')"
                :tone="statusTone(documentDetail?.status ?? '')"
              />
            </dd>
          </div>
          <div>
            <dt class="text-xs uppercase tracking-wide text-text-3">
              Pages
            </dt>
            <dd class="mt-1 text-sm text-text-2">
              {{ documentDetail?.total_pages ?? '—' }}
            </dd>
          </div>
          <div>
            <dt class="text-xs uppercase tracking-wide text-text-3">
              Uploaded
            </dt>
            <dd class="mt-1 text-sm text-text-2">
              {{ formatDate(documentDetail?.created_at ?? null) }}
            </dd>
          </div>
        </dl>

        <InlineNotice
          v-if="documentDetail?.status === 'error' && documentDetail.error_message != null"
          class="mt-3"
          :message="documentDetail.error_message"
        />
      </Panel>

      <!--
        The progress of a document that is being processed (CA-10). The
        progress lives in the job, not in the document.
      -->
      <Panel
        v-if="jobProgress !== null"
        title="Progress"
      >
        <ProgressBar
          :percentage="jobProgress.progress"
          label="Analysis progress"
        />
        <p
          class="mt-2 text-sm text-text-2"
          role="status"
        >
          {{ jobProgress.current_step ? humanizeKey(jobProgress.current_step) : 'Waiting for the next step' }}
        </p>
        <p class="mt-1 text-xs text-text-3">
          {{ statusLabel(jobProgress.status) }} · Duration: {{ formatDuration(jobProgress.duration_ms ?? null) }}
        </p>
      </Panel>

      <Panel :title="resultTitle">
        <Loading v-if="loadingAnalysis" />

        <InlineNotice
          v-else-if="analysisError !== null"
          :message="analysisError"
        />

        <!--
          The analysis does not exist yet (CA-11): it is said, but no empty
          analysis is invented.
        -->
        <EmptyState
          v-else-if="analysis === null"
          :title="resultTitle"
          :text="messageWithoutAnalysis"
        />

        <template v-else>
          <h2 class="text-base font-semibold text-text">
            Executive summary
          </h2>
          <p class="mt-1 text-sm text-text-2">
            {{ analysis.executive_summary ?? 'No executive summary' }}
          </p>

          <h2 class="mt-4 text-base font-semibold text-text">
            Vulnerabilities
          </h2>

          <EmptyState
            v-if="analysis.risks.length === 0"
            title="No vulnerabilities found"
            text="The model found no vulnerabilities in this document. This does not mean that none exist."
          />

          <table
            v-else
            class="w-full border-collapse text-sm"
          >
            <caption class="sr-only">
              Vulnerabilities found, with details, confidence, and evidence pages
            </caption>
            <thead>
              <tr>
                <th
                  scope="col"
                  class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
                >
                  <span class="text-xs uppercase tracking-wide text-text-3">
                    Vulnerability
                  </span>
                </th>
                <th
                  scope="col"
                  class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
                >
                  <span class="text-xs uppercase tracking-wide text-text-3">
                    Confidence
                  </span>
                </th>
                <th
                  scope="col"
                  class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
                >
                  <span class="text-xs uppercase tracking-wide text-text-3">
                    Evidence
                  </span>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="risk in analysis.risks"
                :key="risk.key"
                class="border-b border-border"
              >
                <td class="px-2 py-1.5 align-top">
                  <p class="font-semibold text-text-2">
                    {{ risk.title }}
                  </p>
                  <p class="text-text-2">
                    {{ risk.description }}
                  </p>
                  <!--
                    The extracted fields are shown with their labels: a reading
                    surface does not show a raw payload (section 14, ADR-79).
                  -->
                  <dl
                    v-if="Object.keys(risk.data).length > 0"
                    class="mt-1 grid gap-1"
                  >
                    <div
                      v-for="(field, position) in fieldsOf(risk.data)"
                      :key="position"
                    >
                      <dt class="text-xs uppercase tracking-wide text-text-3">
                        {{ field.label }}
                      </dt>
                      <dd class="text-sm text-text-2">
                        {{ field.text }}
                      </dd>
                    </div>
                  </dl>
                </td>
                <td class="px-2 py-1.5 align-top">
                  <StatusBadge
                    v-if="risk.confidence !== ''"
                    :text="confidenceLabel(risk.confidence)"
                    :tone="confidenceTone(risk.confidence)"
                  />
                </td>
                <td class="px-2 py-1.5 align-top text-text-2">
                  Pages {{ risk.evidence.pages.join(', ') }}
                  <p
                    v-if="risk.evidence.quote !== ''"
                    class="mt-1 text-xs text-text-3"
                  >
                    {{ risk.evidence.quote }}
                  </p>
                </td>
              </tr>
            </tbody>
          </table>

          <h2 class="mt-4 text-base font-semibold text-text">
            Block details
          </h2>

          <EmptyState
            v-if="!loadingBlocks && blocksError === null && blocks.length === 0"
            title="Analysis has no blocks"
            text="There is no source data to display for this document."
          />

          <Loading v-else-if="loadingBlocks" />
          <InlineNotice
            v-else-if="blocksError !== null"
            :message="blocksError"
          />

          <div
            v-else-if="blocks.length > 0"
            class="mt-2 max-h-96 overflow-y-auto"
          >
            <table class="w-full border-collapse text-sm">
              <caption class="sr-only">
                Summary and extracted data for each analysis block
              </caption>
              <thead>
                <tr>
                  <th
                    scope="col"
                    class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
                  >
                    <span class="text-xs uppercase tracking-wide text-text-3">
                      Summary
                    </span>
                  </th>
                  <th
                    scope="col"
                    class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
                  >
                    <span class="text-xs uppercase tracking-wide text-text-3">
                      Extracted data
                    </span>
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="block in blocks"
                  :key="block.index"
                  class="border-b border-border"
                >
                  <td class="px-2 py-1.5 align-top text-text-2">
                    {{ block.summary }}
                  </td>
                  <td class="px-2 py-1.5 align-top text-text-2">
                    <p
                      v-if="block.data.length === 0"
                      class="text-text-3"
                    >
                      —
                    </p>
                    <!--
                      One labeled list per extracted record: the fields are
                      customer-defined (PP-13), so their keys are humanized and
                      no payload is dumped (section 14, ADR-79).
                    -->
                    <div
                      v-else
                      class="space-y-2"
                    >
                      <dl
                        v-for="(item, position) in block.data"
                        :key="position"
                        class="grid gap-1"
                      >
                        <div
                          v-for="(field, fieldPosition) in fieldsOf(item)"
                          :key="fieldPosition"
                        >
                          <dt class="text-xs uppercase tracking-wide text-text-3">
                            {{ field.label }}
                          </dt>
                          <dd class="text-sm text-text-2">
                            {{ field.text }}
                          </dd>
                        </div>
                      </dl>
                    </div>
                  </td>
                </tr>
              </tbody>
            </table>
            <nav
              v-if="totalBlocksPages > 1"
              class="mt-2 flex items-center justify-between"
              aria-label="Block pagination"
            >
              <Button
                id="blocks-previous-page"
                variant="secondary"
                :disabled="blocksPage <= 1"
                @click="changeBlocksPage(-1)"
              >
                Previous
              </Button>
              <span class="text-xs text-text-3">Page {{ blocksPage }} of {{ totalBlocksPages }} · {{ totalBlocks }} blocks</span>
              <Button
                id="blocks-next-page"
                variant="secondary"
                :disabled="blocksPage >= totalBlocksPages"
                @click="changeBlocksPage(1)"
              >
                Next
              </Button>
            </nav>
          </div>
        </template>
      </Panel>
    </template>
  </div>
</template>
