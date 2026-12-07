<script setup lang="ts">
/**
 * Document analysis (HU-07) and reanalysis with the current template
 * (HU-10).
 *
 * This view **starts** the browser pipeline and displays its progress. The
 * pipeline itself (ETL, Map-Reduce) lives in `services/`; this view manages the
 * user flow:
 *
 * 1. The active template: the server supplies the instruction and schema;
 *    the apiClient does not invent them (SP-08).
 * 2. The model must be available on the device (HU-05). If it is not, the
 *    view explains this and offers to download it.
 * 3. The PDF is read **on this device**: request a signed URL and download
 *    from private storage. The bytes **do not** pass through the API (CA-10).
 * 4. The local pipeline and its progress, persisted in the HU-08 job.
 * 5. Submit the result; this is the **only** request containing analysis data.
 * 6. Display the result: executive summary and risks with their evidence.
 *
 * Chunk size is **derived** from the context window of the configured model
 * (CA-03).
 *
 * The API persists job tracking; the PDF and its text remain in the browser.
 *
 * **The view has two modes**, determined by the route: analysis (HU-07) and
 * reanalysis (HU-10). The flow is the same—template, PDF, pipeline, progress,
 * and result submission. What changes is how the job is opened and checked
 * before starting. Reanalysis also **does not ask the user to select a file**:
 * it downloads the PDF from private storage through a signed URL, as in
 * analysis (CA-01).
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useRouter } from 'vue-router'

import { apiClient, errorFromResponse } from '@/api/client'
import InlineNotice from '@/components/InlineNotice.vue'
import ProgressBar from '@/components/ProgressBar.vue'
import Button from '@/components/Button.vue'
import SelectField from '@/components/SelectField.vue'
import ModelDownloadDialog from '@/components/ModelDownloadDialog.vue'
import EmptyState from '@/components/EmptyState.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import Panel from '@/components/Panel.vue'
import { confidenceLabel } from '@/shared/confidence'
import { createWebLLMAnalysisEngine } from '@/services/webllmAnalysisEngine'
import WebGpuNotice from '@/components/WebGpuNotice.vue'
import { createDeepSeekAnalysisEngine } from '@/services/deepseekAnalysisEngine'
import { modelSizeInBytes, isModelCached } from '@/services/browserAnalysisEngine'
import {
  analyzePages,
  calculateMapInputTokenBudget,
  countInferenceBlocks,
  type AnalysisEngine,
  type AnalysisTemplate,
  type AnalysisProgress,
  type Risk,
  type AnalysisResult,
} from '@/services/analysisPipeline'
import { extractPdfPages } from '@/services/pdfPipeline'
import { cleanPageText } from '@/services/textPipeline'
import {
  evaluateReanalysis,
  readAnalysisComparison,
  type AnalysisComparison,
  type ReanalysisStatus,
} from '@/services/reanalysis'
import { pagesPerChunk } from '@/services/chunkSize'
import { listTemplates, type Template } from '@/services/templates'
import { completeQueuedDocument, getNextQueuedDocument } from '@/services/analysisQueue'
import {
  deleteOfflinePackage,
  deletePendingResult,
  getOfflinePackage,
  getPendingResult,
  saveOfflinePackage,
  savePendingResult,
  syncPendingResults,
  type OfflineAnalysisPackage,
} from '@/services/analysisOutbox'
import { useCapabilitiesStore } from '@/stores/capabilities'
import { useDownloadsStore } from '@/stores/downloads'
import { useModelStore } from '@/stores/model'
import { useSessionStore } from '@/stores/session'

const route = useRoute()
const router = useRouter()
const modelStore = useModelStore()
const downloads = useDownloadsStore()
const capabilities = useCapabilitiesStore()
const session = useSessionStore()

/** Current view phase. */
type Phase = 'preparing' | 'ready' | 'analyzing' | 'sending' | 'finished'

const phase = ref<Phase>('preparing')
const documentHasArchivedFile = ref(false)
/** View mode: analysis (HU-07) or reanalysis (HU-10). */
const isReanalysis = computed(() => route.name === 'document-reanalysis')
/** Active template: analysis instruction and schema. */
const template = ref<AnalysisTemplate | null>(null)
const offlinePackage = ref<OfflineAnalysisPackage | null>(null)
const offlinePackageSaved = ref(false)
const online = ref(navigator.onLine)
const availableTemplates = ref<Template[]>([])
const selectedTemplateId = ref('')
/** The organization owns templates and none of them is active (ADR-52). */
const organizationHasInactiveTemplates = ref(false)
/** Latest error message, displayed in the view rather than a toast. */
const error = ref<string | null>(null)
const successMessage = ref<string | null>(null)
/** Notice tone: a submission failure is a warning, not an error. */
const errorTone = ref<'error' | 'warning'>('error')
/** Latest progress event reported by the pipeline. */
const progress = ref<AnalysisProgress | null>(null)
/** Displayed percentage; it never decreases (CA-09). */
const percentage = ref(0)
const jobId = ref<string | null>(null)
const elapsedTime = ref('00:00')
const jobStatus = ref<string | null>(null)
/** The job activities, with the canonical API field names. */
const jobActivities = ref<Array<{
  report_id: string
  type: string
  message: string | null
  start_page: number | null
  end_page: number | null
  duration_ms: number | null
  created_at: string
}>>([])
let jobTimer: ReturnType<typeof setInterval> | null = null
let redirectTimer: ReturnType<typeof setTimeout> | null = null
let reportQueue: Promise<void> = Promise.resolve()
/** Analysis result, once complete. */
const result = ref<AnalysisResult | null>(null)
/**
  * Comparison with the previous analysis, when returned by the API.
  *
  * It is **informational**: it alerts but does not block or roll back (S8).
  * No comparison is shown for the document's first analysis.
 */
const comparison = ref<AnalysisComparison | null>(null)
/** Analysis completed, but the result could not be submitted (SP-09). */
const pendingSubmission = ref(false)
/** Whether the model is on this device; `null` until checked. */
const modelReady = ref<boolean | null>(null)
/** Whether the model download dialog is open. */
const modelDialog = ref(false)
/** Number of document chunks, shown before starting. */
const totalChunks = ref(0)
/** Sanitized events: they never include the prompt or the model output. */
const consoleEvents = ref<string[]>(['Console ready. Document content is not displayed here.'])
const inferenceRunning = ref(false)
const inferenceSeconds = ref(0)
let inferenceTimer: ReturnType<typeof setInterval> | null = null

const inferenceStatus = computed(() => {
  if (!inferenceRunning.value) return null
  const minutes = String(Math.floor(inferenceSeconds.value / 60)).padStart(2, '0')
  const seconds = String(inferenceSeconds.value % 60).padStart(2, '0')
  return `Inference in progress: ${minutes}:${seconds}; no response from the model yet. This timer measures waiting time, not generated tokens. Each request is limited to 2 minutes.`
})

function logConsoleEvent(message: string): void {
  const time = new Date().toLocaleTimeString('en-US', { hour12: false })
  consoleEvents.value = [...consoleEvents.value, `[${time}] ${message}`].slice(-30)
}

/** Document being analyzed, identified by the route. */
const documentId = computed(() => {
  const value = route.params['id']
  if (Array.isArray(value)) return value[0] ?? ''
  return value ?? ''
})

/** The model configuration determines the model and chunk size. */
const configuration = computed(() => {
  if (modelStore.configuration !== null) {
    return {
      model: modelStore.configuration.model,
      contextWindow: modelStore.configuration.context_window,
      overlapPages: modelStore.configuration.overlap_pages,
      temperature: modelStore.configuration.temperature,
    }
  }
  const offlineModel = offlinePackage.value?.model
  return offlineModel === undefined ? null : {
    model: offlineModel.key,
    contextWindow: offlineModel.contextWindow,
    overlapPages: offlineModel.overlapPages,
    temperature: offlineModel.temperature,
  }
})

/** The chosen model, in the role catalog. */
const selectedModel = computed(
  () => modelStore.models.find((item) => item.key === configuration.value?.model) ?? null,
)
const usesExternalProvider = computed(() => selectedModel.value?.provider === 'deepseek')

/** The bytes the model takes on the device. */
const modelBytes = computed(() => modelSizeInBytes(selectedModel.value?.estimated_vram_mb ?? 0))

/** The status of the model on this device. */
const modelStatus = computed(() =>
  configuration.value === null ? null : downloads.statusOf(configuration.value.model),
)

/** The pages per chunk: they come from the context window (CA-03). */
const modelPagesPerChunk = computed(() =>
  configuration.value === null ? 0 : pagesPerChunk(configuration.value.contextWindow),
)

/** Analysis is available when a template and selected model are available. */
const canAnalyze = computed(
  () => phase.value === 'ready' && template.value !== null
    && (documentHasArchivedFile.value || offlinePackage.value !== null)
    && (usesExternalProvider.value || modelReady.value === true)
    // A local model needs WebGPU: without it the analysis cannot start
    // (SP-01). The screen says so instead of failing later (Gate 7).
    && (usesExternalProvider.value || capabilities.compatible === true),
)

/** What the pipeline is doing right now. */
const progressDescription = computed(() => {
  if (inferenceStatus.value !== null) return inferenceStatus.value
  const event = progress.value
  if (event === null) return ''
  switch (event.stage) {
    case 'extraction':
      return 'Extracting PDF text page by page on this device.'
    case 'block':
      return `Block ${event.completed} of ${event.total} analyzed. Pages ${event.startPage}-${event.endPage}.`
    case 'reduce':
      return `Consolidating partial summaries: ${event.completed} of ${event.total}.`
    default:
      return ''
  }
})

/** The text of any error. */
function messageOf(failure: unknown, fallback: string): string {
  return failure instanceof Error ? failure.message : fallback
}

onMounted(() => {
  window.addEventListener('online', updateNetworkState)
  window.addEventListener('offline', updateNetworkState)
  window.addEventListener('online', retryPending)
  void prepare()
})

watch(documentId, (next, previous) => {
  if (next !== previous) void prepare()
})

onUnmounted(() => {
  window.removeEventListener('online', updateNetworkState)
  window.removeEventListener('offline', updateNetworkState)
  window.removeEventListener('online', retryPending)
  stopInferenceTimer()
  stopJobPolling()
  if (redirectTimer !== null) clearTimeout(redirectTimer)
})

/**
 * Prepares the analysis: configuration, template and model.
 *
 * The PDF is **not** requested here: it is requested when the analysis
 * starts, so the document is not downloaded from storage if it ends up not
 * being analyzed.
 *
 * In reanalysis mode, first verify that the document can be
 * reanalyzed (S5): if it cannot, the reason is shown on screen and the flow
 * ends, without opening a job and without downloading the PDF.
 */
async function prepare(): Promise<void> {
  phase.value = 'preparing'
  documentHasArchivedFile.value = false
  error.value = null
  offlinePackage.value = null
  offlinePackageSaved.value = false
  try {
    const userId = session.session?.user.id
    if (userId === undefined) throw new Error('The authenticated user could not be identified.')
    if (navigator.onLine) {
      const documentResponse = await apiClient.GET('/api/v1/documents/{document_id}', {
        params: { path: { document_id: documentId.value } },
      })
      if (!documentResponse.response.ok) {
        throw errorFromResponse(documentResponse.error, documentResponse.response.status)
      }
      if (documentResponse.data?.data?.has_file !== true) {
        errorTone.value = 'warning'
        error.value = 'This document has no archived PDF. Return to Documents and retry the upload before analyzing it.'
        return
    // The device is inspected before anything else: a local analysis needs
    // WebGPU, and the screen has to say so before the analysis starts
    // (SP-01, Gate 7). The detection runs once and is not repeated.
    await capabilities.detect()
      }
      documentHasArchivedFile.value = true
    }
    if (!navigator.onLine) {
      if (isReanalysis.value) throw new Error('Reanalysis requires a connection. Only prepared first-time analyses are available offline.')
      const savedPackage = await getOfflinePackage(userId, documentId.value)
      if (savedPackage === null) {
        throw new Error('This document is not prepared for offline analysis. Connect and prepare it first.')
      }
      offlinePackage.value = savedPackage
      template.value = {
        templateId: savedPackage.template.templateId,
        version: savedPackage.template.version,
        instruction: savedPackage.template.instruction,
        schema: savedPackage.template.schema,
      }
      selectedTemplateId.value = savedPackage.template.templateId
      modelReady.value = await isModelCached(savedPackage.model.key)
      if (!modelReady.value) throw new Error('The model for this offline package is no longer available on this device.')
      const pending = await getPendingResult(userId, documentId.value)
      if (pending !== null) {
        result.value = pending.result
        pendingSubmission.value = true
        phase.value = 'finished'
        return
      }
      phase.value = 'ready'
      return
    }
    await modelStore.load()
    if (modelStore.configuration === null) {
      throw new Error(
        'Could not load model configuration. Check your connection and try again.',
      )
    }
    await capabilities.detect()
    const visibleTemplates = await listTemplates()
    // Every active version is offered, the generic system template included: the
    // API already returns it (the read policy covers `organization_id is null`)
    // and an organization that owns templates must not lose the generic one.
    availableTemplates.value = visibleTemplates.filter((option) => option.active)
    const organizationTemplates = visibleTemplates.filter((option) => !option.isSystemTemplate)
    const organizationHasActive = organizationTemplates.some((option) => option.active)
    // ADR-52: the generic template is a fallback for an organization that has not
    // defined its own, never a silent substitute for one it has defined. When the
    // organization owns templates and none is active, the generic version is
    // selected and the screen says so.
    organizationHasInactiveTemplates.value = organizationTemplates.length > 0 && !organizationHasActive
    if (isReanalysis.value) {
      template.value = await requestActiveTemplate()
      selectedTemplateId.value = template.value.templateId
    } else {
      const defaultTemplate = organizationHasActive
        ? availableTemplates.value.find((option) => !option.isSystemTemplate)
        : availableTemplates.value[0]
      if (defaultTemplate === undefined) {
        throw new Error('No active template versions are available for analysis.')
      }
      selectTemplate(defaultTemplate.template_id)
    }
    modelReady.value = selectedModel.value?.provider === 'deepseek'
      ? true
      : await isModelCached(modelStore.configuration.model)
    if (isReanalysis.value) {
      const status = await readReanalysisStatus()
      if (!status.canReanalyze) {
// Without reanalysis, there is no job or PDF: keep the reason on screen and
// stop the flow here.
        errorTone.value = 'warning'
        error.value = status.message ?? 'This document cannot be reanalyzed.'
        return
      }
    }
    phase.value = 'ready'
    offlinePackageSaved.value = (await getOfflinePackage(userId, documentId.value)) !== null
    const pending = await getPendingResult(userId, documentId.value)
    if (pending !== null) {
      result.value = pending.result
      pendingSubmission.value = true
      phase.value = 'finished'
    }
    if (!isReanalysis.value && getNextQueuedDocument() === documentId.value) void analyze()
  } catch (failure) {
    errorTone.value = 'error'
    error.value = messageOf(failure, 'Could not prepare document analysis.')
  }
}

/** The analysis choice is local to the document; it does not activate the global template. */
function selectTemplate(templateId: string): void {
  selectedTemplateId.value = templateId
  const selected = availableTemplates.value.find(
    (option) => option.template_id === templateId,
  )
  template.value = selected === undefined
    ? null
    : {
        templateId: selected.template_id,
        version: selected.version,
        instruction: selected.instruction,
        schema: selected.schema,
      }
}

const selectedTemplateText = computed(() => {
  const selected = availableTemplates.value.find(
    (option) => option.template_id === template.value?.templateId,
  )
  return selected === undefined
    ? (template.value?.templateId ?? 'No template selected')
    : `${selected.name} · v${selected.version}`
})

const templateOptions = computed(() =>
  availableTemplates.value.map((option) => ({
    value: option.template_id,
    text: `${option.name} · v${option.version}${option.isSystemTemplate ? ' · generic' : ''}`,
  })),
)

/**
 * Reanalysis status: whether it is available and why not.
 *
 * It is a read-only query: the UI decides if it offers the action (CA-04)
 * without depending on the results query.
 */
async function readReanalysisStatus(): Promise<ReanalysisStatus> {
  const response = await apiClient.GET('/api/v1/documents/{document_id}/reanalyze', {
    params: { path: { document_id: documentId.value } },
  })
  if (!response.response.ok) {
    throw errorFromResponse(response.error, response.response.status)
  }
  return evaluateReanalysis(response.data?.data)
}

/** The active template: the server decides the instruction and the schema. */
async function requestActiveTemplate(): Promise<AnalysisTemplate> {
  const response = await apiClient.GET('/api/v1/templates/active', {})
  if (!response.response.ok) {
    throw errorFromResponse(response.error, response.response.status)
  }
  const data = response.data?.data
  if (data === null || data === undefined) {
    throw new Error('The API did not return the active template.')
  }
  return {
    templateId: data.template_id,
    version: data.version,
    instruction: data.instruction,
    schema: data.schema,
  }
}

/**
 * The PDF, on this device.
 *
 * The signed URL is requested and the file is downloaded from the private
 * storage: the bytes **do not** go to the API (CA-10). The request with the
 * document content is the one of the already processed result.
 */
async function requestPdf(): Promise<File> {
  if (offlinePackage.value !== null) {
    return new File([offlinePackage.value.pdf], 'document.pdf', { type: 'application/pdf' })
  }
  const response = await apiClient.GET('/api/v1/documents/{document_id}/download', {
    params: { path: { document_id: documentId.value } },
  })
  if (!response.response.ok) {
    throw errorFromResponse(response.error, response.response.status)
  }
  const data = response.data?.data
  if (data === null || data === undefined) {
    throw new Error('The API did not return a document download URL.')
  }
  const download = await fetch(data.signed_url)
  if (!download.ok) {
    throw new Error('Could not download the PDF from private storage.')
  }
  const bytes = await download.blob()
  return new File([bytes], 'document.pdf', { type: 'application/pdf' })
}

/**
 * Start an analysis or reanalysis job.
 *
 * Reanalysis **does not** use `POST /api/v1/jobs`; it has its own endpoint,
 * which checks the document preconditions (archived, no live job, with a
 * previous analysis and with a different current template) and opens a job of
 * type `reanalysis` (ADR-48). The job of the previous analysis is not
 * touched.
 */
async function openJob(): Promise<{ id: string; status: string }> {
  if (isReanalysis.value) {
    const opening = await apiClient.POST('/api/v1/documents/{document_id}/reanalyze', {
      params: { path: { document_id: documentId.value } },
    })
    if (!opening.response.ok) {
      throw errorFromResponse(opening.error, opening.response.status)
    }
    const data = opening.data?.data
    if (data === null || data === undefined) {
      throw new Error('The API did not return the reanalysis job.')
    }
    return { id: data.job_id, status: 'queued' }
  }
  const opening = await apiClient.POST('/api/v1/jobs', {
    body: { document_id: documentId.value },
  })
  if (!opening.response.ok) {
    throw errorFromResponse(opening.error, opening.response.status)
  }
  const job = opening.data?.data
  if (job === null || job === undefined) {
    throw new Error('The API did not return the job.')
  }
  return { id: job.id, status: job.status }
}

/**
 * Runs the pipeline and sends the result.
 *
 * The order is the one of the user story: the PDF, the text, the chunks, the
 * map and the reduce, and finally the submission.
 */
async function analyze(): Promise<void> {
  if (!canAnalyze.value) return
  const config = configuration.value
  const activeTemplate = template.value
  if (config === null || activeTemplate === null) return

  error.value = null
  result.value = null
  comparison.value = null
  pendingSubmission.value = false
  progress.value = null
  percentage.value = 0
  totalChunks.value = 0
  consoleEvents.value = []
  logConsoleEvent(
    isReanalysis.value ? 'Reanalysis started on this device.' : 'Analysis started on this device.',
  )
  // The requirement is stated before the analysis starts: a device without
  // WebGPU cannot run the local model (SP-01, Gate 7).
  if (!usesExternalProvider.value && capabilities.compatible !== true) {
    errorTone.value = 'error'
    error.value =
      'Local analysis runs in this browser and needs WebGPU, which this device does not provide. The analysis cannot start here.'
    phase.value = 'ready'
    return
  }

  phase.value = 'analyzing'

// Local engines must be downloaded. A remote provider uses no device storage
// and is not checked against the Cache API.
  const configuredModel = modelStore.models.find((item) => item.key === config.model)
  if (configuredModel?.provider !== 'deepseek' && !(await isModelCached(config.model))) {
    modelReady.value = false
    phase.value = 'ready'
    errorTone.value = 'warning'
    error.value =
      'The model is not on this device. Download it to analyze this document; it only needs to be downloaded once.'
    modelDialog.value = true
    return
  }

  if (navigator.onLine && offlinePackage.value === null) {
    try {
      const job = await openJob()
      jobId.value = job.id
      jobStatus.value = job.status
      await reportJob(0, 'Analysis started', 'extraction', 'Analysis queued.')
      startJobPolling()
    } catch (failure) {
      errorTone.value = 'error'
      error.value = messageOf(failure, 'Could not start analysis tracking.')
      phase.value = 'ready'
      return
    }
  }

  let browserModel: { model: AnalysisEngine; close: () => void } | null = null
  try {
// 1. The PDF on this device.
    logConsoleEvent('Requesting the PDF from private storage.')
    const file = await requestPdf()
    logConsoleEvent('PDF downloaded to this device.')
// 2. Extract text page by page.
    const pages = await extractPdfPages(file)
    const text = pages.map(cleanPageText)
    logConsoleEvent(`Text extracted locally: ${pages.length} pages.`)
    await reportJob(5, 'Extracting text', 'extraction', 'Text extracted locally.')
// 3. Create chunks using the size derived from the model's context window.
    const chunkPages = pagesPerChunk(config.contextWindow)
    const availableInputTokens = calculateMapInputTokenBudget(
      config.contextWindow,
      activeTemplate,
    )
    totalChunks.value = countInferenceBlocks(
      text,
      chunkPages,
      config.overlapPages,
      availableInputTokens,
    )
    logConsoleEvent(`Planned inference requests: ${totalChunks.value}.`)
// 4. Run map and reduce with the browser engine.
    browserModel = configuredModel?.provider === 'deepseek'
      ? createDeepSeekAnalysisEngine()
      : await createWebLLMAnalysisEngine(config.model)
    logConsoleEvent(configuredModel?.provider === 'deepseek'
      ? 'Warning: document text is being sent to DeepSeek for cloud inference.'
      : 'Local model ready. Inference started; generating and validating JSON.')
    startInferenceTimer()
    const output = await analyzePages(text, {
      template: activeTemplate,
      pagesPerChunk: chunkPages,
      overlap: config.overlapPages,
      availableInputTokens,
      temperature: config.temperature,
      model: browserModel.model,
      onProgress: recordProgress,
    })
    result.value = output
    logConsoleEvent('Inference completed and output validated.')
    const userId = session.session?.user.id
    if (userId === undefined) throw new Error('The authenticated user could not be identified.')
    await savePendingResult(userId, documentId.value, output)
    if (!navigator.onLine) {
      pendingSubmission.value = true
      phase.value = 'finished'
      successMessage.value = 'Analysis completed offline. The result is saved on this device and will be sent when the connection returns.'
      await deleteOfflinePackage(userId, documentId.value)
      offlinePackageSaved.value = false
      return
    }
// 5. Submit the results: the only request containing document content.
    phase.value = 'sending'
    logConsoleEvent('Sending only the processed result to the server.')
    await sendResult(output)
    await deletePendingResult(userId, documentId.value)
    await deleteOfflinePackage(userId, documentId.value)
    offlinePackageSaved.value = false
    await waitForReports()
    pendingSubmission.value = false
    phase.value = 'finished'
    logConsoleEvent(
      isReanalysis.value
        ? 'Reanalysis completed and results saved.'
        : 'Analysis completed and results saved.',
    )
    const isQueueHead =
      !isReanalysis.value && getNextQueuedDocument() === documentId.value
    const next = isQueueHead
      ? completeQueuedDocument(documentId.value)
      : null
    if (next !== null) {
      await router.push({ name: 'document-analysis', params: { id: next } })
    } else {
      successMessage.value = isReanalysis.value
        ? 'Reanalysis completed and saved successfully. Returning to reports...'
        : 'Analysis completed and saved successfully. Returning to reports...'
      redirectTimer = setTimeout(() => {
        void router.push({ name: 'documents' })
      }, 1200)
    }
  } catch (failure) {
// A submission failure is not an analysis failure: the local result exists;
// it still needs to be sent (SP-09).
    if (result.value !== null) {
      const userId = session.session?.user.id
      if (userId !== undefined) {
        try {
          await savePendingResult(userId, documentId.value, result.value)
        } catch {
          error.value = 'The analysis finished, but this device could not save the result locally. Keep this tab open and retry sending.'
        }
      }
      pendingSubmission.value = true
      errorTone.value = 'warning'
      error.value =
        'Analysis completed on this device, but the result could not be sent. Retry sending without running the analysis again.'
    } else {
      if (jobId.value !== null) {
        void reportJob(
          percentage.value,
          'Analysis stopped',
          'persistence',
          'Analysis ended with an error.',
          'error',
          'Analysis failed in the browser.',
        )
      }
      errorTone.value = 'error'
      error.value = messageOf(failure, 'Could not complete document analysis.')
      logConsoleEvent('Analysis stopped. See the error details above.')
    }
    phase.value = result.value === null ? 'ready' : 'finished'
  } finally {
    stopInferenceTimer()
// Always close the engine; otherwise the Web Worker remains active on the
// device and the next analysis cannot start.
    browserModel?.close()
  }
}

function startInferenceTimer(): void {
  stopInferenceTimer()
  inferenceSeconds.value = 0
  inferenceRunning.value = true
  inferenceTimer = setInterval(() => {
    inferenceSeconds.value += 1
  }, 1000)
}

function stopInferenceTimer(): void {
  if (inferenceTimer !== null) clearInterval(inferenceTimer)
  inferenceTimer = null
  inferenceRunning.value = false
}

/** Records the progress of the pipeline. The percentage never goes down. */
function recordProgress(event: AnalysisProgress): void {
  progress.value = event
  if (event.stage === 'block') {
    logConsoleEvent(
      `Block ${event.completed} of ${event.total} completed (pages ${event.startPage}-${event.endPage}).`,
    )
  } else if (event.stage === 'reduce') {
    logConsoleEvent(`Consolidation: ${event.completed} of ${event.total}.`)
  }
  const advance = event.total > 0
    ? event.stage === 'block'
      ? Math.floor(5 + (event.completed * 85) / event.total)
      : Math.floor(90 + (event.completed * 8) / event.total)
    : 0
  if (advance > percentage.value) percentage.value = advance
  const type = event.stage === 'block' ? 'block' : 'reduce'
  const message = event.stage === 'block'
     ? `Block ${event.completed} of ${event.total} completed.`
     : `Consolidation ${event.completed} of ${event.total}.`
  reportQueue = reportQueue.then(() => reportJob(
    percentage.value,
    progressDescription.value,
    type,
    message,
    'in_progress',
    undefined,
    event.startPage,
    event.endPage,
  ))
}

async function reportJob(
  progressValue: number,step: string,type: 'extraction' | 'block' | 'reduce' | 'persistence',
  message: string,
  status: 'in_progress' | 'error' = 'in_progress',
  errorMessage?: string,
  startPage?: number,
  endPage?: number,
): Promise<void> {
  const id = jobId.value
  if (id === null) return
  const activity = {
    report_id: crypto.randomUUID(),
    type: type,
    message: message,
    ...(startPage === undefined ? {} : { start_page: startPage }),
    ...(endPage === undefined ? {} : { end_page: endPage }),
  }
  const activityType = {
    extraction: 'extraction',
    block: 'chunk',
    reduce: 'reduce',
    persistence: 'persistence',
  } as const satisfies Record<typeof type, 'extraction' | 'chunk' | 'reduce' | 'persistence'>
  const apiType = activityType[type]
  for (let attempt = 0; attempt < 3; attempt += 1) {
    try {
      const response = await apiClient.POST('/api/v1/jobs/{job_id}/progress', {
        params: { path: { job_id: id } },
        body: {
          status: status,
          progress: progressValue,
          current_step: step,
          error_message: errorMessage ?? null,
          activities: [{ report_id: activity.report_id, type: apiType, message: activity.message, ...(startPage === undefined ? {} : { start_page: startPage }), ...(endPage === undefined ? {} : { end_page: endPage }) }],
        },
      })
      if (response.response.ok) return
    } catch {
// Retry this operation; analysis results do not depend on the progress channel.
    }
    if (attempt < 2) await new Promise((resolve) => setTimeout(resolve, 250 * (attempt + 1)))
  }
// Persisting the result is the source of truth for analysis success. A failed
// auxiliary progress report must not turn a persisted analysis into a false
// submission error.
  logConsoleEvent('Progress update could not be reported; analysis continues.')
}

async function waitForReports(): Promise<void> {
  await reportQueue
}

function toApiRisk(risk: Risk) {
  return {
    key: risk.key,
    title: risk.title,
    description: risk.description,
    data: risk.data,
    evidence: { pages: risk.evidence.pages, quote: risk.evidence.quote },
    confidence: risk.confidence,
  }
}

function startJobPolling(): void {
  stopJobPolling()
  void readJob()
  jobTimer = setInterval(() => void readJob(), 2000)
}

function stopJobPolling(): void {
  if (jobTimer !== null) clearInterval(jobTimer)
  jobTimer = null
}

async function readJob(): Promise<void> {
  const id = jobId.value
  if (id === null) return
  try {
    const response = await apiClient.GET('/api/v1/jobs/{job_id}', {
      params: { path: { job_id: id } },
    })
    if (!response.response.ok) return
    const job = response.data?.data
    if (job === null || job === undefined) return
    jobStatus.value = job.status
    percentage.value = Math.max(percentage.value, job.progress)
    const seconds = Math.floor((job.duration_ms ?? 0) / 1000)
    elapsedTime.value = `${String(Math.floor(seconds / 60)).padStart(2, '0')}:${String(Math.max(0, seconds % 60)).padStart(2, '0')}`
    jobActivities.value = (job.activities ?? []).map((activity) => ({
      report_id: activity.report_id,
      type: activity.type,
      message: activity.message,
      start_page: activity.start_page,
      end_page: activity.end_page,
      duration_ms: activity.duration_ms,
      created_at: activity.created_at,
    }))
    if (!['queued', 'in_progress'].includes(job.status)) stopJobPolling()
  } catch {
// Analysis continues in the Worker; the next cycle retries the read.
  }
}

/**
 * Sends the result of the analysis.
 *
 * What is sent is the already processed result: the document text does not
 * travel (CA-10). The backend validates everything again (CA-05).
 */
async function sendResult(output: AnalysisResult): Promise<void> {
  const response = await apiClient.POST('/api/v1/documents/{document_id}/analysis', {
    params: { path: { document_id: documentId.value } },
    body: {
// The API contract uses the ratified English names of `RegisterAnalysisRequest`.
      template_id: output.templateId,
      template_version: output.templateVersion,
      executive_summary: output.executiveSummary,
      risks: output.risks.map(toApiRisk),
      summaries: output.blocks.map((block) => ({
        index: block.index,
        start_page: block.startPage,
        end_page: block.endPage,
        summary: block.summary,
        structured_data: block.risks.map(toApiRisk),
      })),
    },
  })
  if (!response.response.ok) {
    throw errorFromResponse(response.error, response.response.status)
  }
// The API returns the comparison with the previous analysis in the same
// resource (ADR-49). It is **informational**: it does not block or roll back.
  comparison.value = readAnalysisComparison(response.data?.data)
}

/** Retries the submission of the result, without analyzing again (SP-09). */
async function resendResult(): Promise<void> {
  if (result.value === null) return
  phase.value = 'sending'
  error.value = null
  try {
    await sendResult(result.value)
    const userId = session.session?.user.id
    if (userId !== undefined) {
      await deletePendingResult(userId, documentId.value)
      await deleteOfflinePackage(userId, documentId.value)
      offlinePackageSaved.value = false
    }
    pendingSubmission.value = false
    phase.value = 'finished'
  } catch {
    pendingSubmission.value = true
    errorTone.value = 'warning'
    error.value =
      'The result still cannot be sent. Check your connection and try again.'
    phase.value = 'finished'
  }
}

async function prepareForOfflineUse(): Promise<void> {
  const userId = session.session?.user.id
  const config = configuration.value
  const selectedTemplate = template.value
  if (!navigator.onLine || userId === undefined || config === null || selectedTemplate === null) return
  if (usesExternalProvider.value) {
    error.value = 'Cloud models cannot be used for offline analysis.'
    errorTone.value = 'warning'
    return
  }
  error.value = null
  try {
    await navigator.storage?.persist()
    const pdf = await requestPdf()
    await saveOfflinePackage(
      userId,
      documentId.value,
      pdf,
      {
        templateId: selectedTemplate.templateId,
        version: selectedTemplate.version,
        instruction: selectedTemplate.instruction,
        schema: selectedTemplate.schema,
      },
      {
        key: config.model,
        contextWindow: config.contextWindow,
        temperature: config.temperature,
        overlapPages: config.overlapPages,
      },
    )
    offlinePackage.value = await getOfflinePackage(userId, documentId.value)
    offlinePackageSaved.value = true
    successMessage.value = 'This document is ready for offline analysis on this device.'
  } catch (failure) {
    errorTone.value = 'error'
    error.value = messageOf(failure, 'Could not prepare this document for offline analysis.')
  }
}

function retryPending(): void {
  const userId = session.session?.user.id
  if (userId === undefined) return
  void syncPendingResults(userId).then(async () => {
    const pending = await getPendingResult(userId, documentId.value)
    if (pending === null && pendingSubmission.value) {
      pendingSubmission.value = false
      successMessage.value = 'The pending analysis result was sent to the server.'
    }
  })
}

function updateNetworkState(): void {
  online.value = navigator.onLine
}

/** Downloads the model on this device (HU-05). */
async function downloadModel(): Promise<void> {
  const config = modelStore.configuration
  if (config === null || usesExternalProvider.value) return
  await downloads.download(
    config.model,
    modelBytes.value,
    undefined,
    capabilities.space?.freeMb,
  )
  modelReady.value = await isModelCached(config.model)
  if (modelReady.value) {
    modelDialog.value = false
    error.value = null
  }
}

/** Returns the badge tone for a risk's confidence level. */
function confidenceTone(confidence: string): 'success' | 'warning' | 'neutral' {
  if (confidence === 'high') return 'success'
  if (confidence === 'medium') return 'warning'
  return 'neutral'
}

/** The text of the main button: according to the mode and the phase of the screen. */
const buttonText = computed(() => {
  const inProgress = phase.value === 'analyzing' || phase.value === 'sending'
  if (isReanalysis.value) return inProgress ? 'Reanalyzing...' : 'Reanalyze document'
  return inProgress ? 'Analyzing...' : 'Analyze document'
})

const visibleJobStatus = computed(() => {
  const labels: Record<string, string> = {
    queued: 'Queued',
    in_progress: 'In progress',
    completed: 'Completed',
    error: 'Error',
    canceled: 'Canceled',
    interrupted: 'Interrupted',
  }
  return jobStatus.value ? labels[jobStatus.value] ?? jobStatus.value : 'Preparing'
})

/**
 * The three groups of the comparison, shown in the same shape.
 *
 * Persisting, new and gone: the server calculates the comparison and here it
 * is only sorted for the screen.
 */
const comparisonGroups = computed(() => {
  const currentComparison = comparison.value
  if (currentComparison === null) return []
  return [
    { title: 'Unchanged', risks: currentComparison.persisting },
    { title: 'New', risks: currentComparison.new },
    { title: 'No longer detected', risks: currentComparison.disappeared },
  ]
})

/** The notice of the drop in findings, empty when there is no notice. */
const comparisonNotice = computed(() => comparison.value?.notice ?? '')

/** The warning about different templates, empty when there is none. */
const comparisonWarning = computed(
  () => comparison.value?.template_warning ?? '',
)
</script>

<template>
  <div class="space-y-6">
    <header class="border-b border-border pb-4">
      <h1 class="text-xl font-semibold text-text">
        {{ isReanalysis ? 'Reanalyze document' : 'Analyze document' }}
      </h1>
      <p class="mt-1 text-sm text-text-3">
        <template v-if="isReanalysis">
          Analyze the document again with the current template.
        </template>
        <template v-else>
          <template v-if="usesExternalProvider">
            Text is sent to DeepSeek for cloud analysis. Use synthetic or non-confidential documents only.
          </template>
          <template v-else>
            Analysis runs on this device. The document never leaves this device.
          </template>
        </template>
      </p>
    </header>

    <Panel :title="isReanalysis ? 'Reanalysis' : 'Setup'">
      <div class="space-y-4">
        <p class="text-sm text-text-2">
          <template v-if="isReanalysis">
            Reanalysis processes the document again with the current template. It takes as long as an analysis.
          </template>
          <template v-else>
            <template v-if="usesExternalProvider">
              The analysis runs on DeepSeek; no model download is needed. Progress is shown here.
            </template>
            <template v-else>
              A 100-page document takes minutes, not seconds. The model runs on this device, and progress is shown here.
            </template>
          </template>
        </p>

        <InlineNotice
          v-if="usesExternalProvider"
          message="Privacy warning: text extracted from this document will be sent to DeepSeek, an external service. Use synthetic or non-confidential documents only."
          tone="warning"
        />

        <InlineNotice
          v-if="!isReanalysis && !usesExternalProvider"
          message="Offline preparation stores this PDF, template, settings, and pending results in this browser on this device until the result is sent. Use only a trusted, private device."
          tone="warning"
        />

        <InlineNotice
          v-if="error !== null"
          :message="error"
          :tone="errorTone"
        />
        <WebGpuNotice v-if="!usesExternalProvider" />


        <InlineNotice
          v-if="successMessage !== null"
          :message="successMessage"
          tone="success"
        />

        <dl class="grid gap-2 border border-border bg-surface-2 p-3 text-sm sm:grid-cols-3">
          <div>
            <dt class="text-text-3">
              Template
            </dt>
            <dd class="break-all text-text">
              {{ selectedTemplateText }}
            </dd>
          </div>
          <div>
            <dt class="text-text-3">
              Model
            </dt>
            <dd class="text-text">
              {{ selectedModel?.name ?? configuration?.model ?? 'Not configured' }}
            </dd>
          </div>
          <div>
            <dt class="text-text-3">
              Chunk size
            </dt>
            <dd class="text-text">
              {{ modelPagesPerChunk }} pages per chunk
            </dd>
          </div>
        </dl>

        <SelectField
          v-if="!isReanalysis"
          id="analysis-template"
          v-model="selectedTemplateId"
          label="Template for this analysis"
          :options="templateOptions"
          :disabled="phase !== 'ready' || templateOptions.length === 0 || offlinePackageSaved"
          help="Only active versions are shown, the generic one included. The selection applies to this analysis and does not change other templates."
          @update:model-value="selectTemplate"
        />

        <InlineNotice
          v-if="!isReanalysis && organizationHasInactiveTemplates"
          message="Your organization has no active template version, so this analysis uses the generic template. Activate one of your own templates to analyze with your own fields."
          tone="warning"
        />

        <div class="flex flex-wrap items-center gap-2">
          <StatusBadge
            v-if="usesExternalProvider"
            text="Cloud model · no download required"
            tone="neutral"
          />
          <StatusBadge
            v-else-if="modelReady === true"
            text="Model available on this device"
            tone="success"
          />
          <StatusBadge
            v-else-if="modelReady === false"
            text="Model not downloaded"
            tone="warning"
          />

          <Button
            v-if="!isReanalysis && !usesExternalProvider && online && !offlinePackageSaved"
            id="prepare-offline-analysis"
            variant="secondary"
            :disabled="phase !== 'ready' || template === null || modelReady !== true"
            @click="prepareForOfflineUse"
          >
            Prepare for offline use
          </Button>

          <StatusBadge
            v-else-if="offlinePackageSaved"
            text="Prepared for offline analysis"
            tone="success"
          />

          <Button
            :id="isReanalysis ? 'reanalyze-document' : 'analyze-document'"
            variant="primary"
            :disabled="!canAnalyze"
            @click="analyze"
          >
            {{ buttonText }}
          </Button>

          <Button
            v-if="modelReady === false"
            id="download-model"
            variant="secondary"
            @click="modelDialog = true"
          >
            Download model
          </Button>
        </div>

        <div class="mt-4 border border-border bg-surface p-3">
          <p class="text-xs font-semibold text-text">
            Analysis console
          </p>
          <ol
            class="mt-2 max-h-48 space-y-1 overflow-y-auto font-mono text-xs text-text-2"
            aria-label="Analysis console"
            aria-live="polite"
            role="log"
          >
            <li
              v-for="(event, index) in consoleEvents"
              :key="`${index}-${event}`"
            >
              {{ event }}
            </li>
          </ol>
          <p
            v-if="inferenceStatus !== null"
            class="mt-2 text-xs text-text-2"
            role="status"
          >
            {{ inferenceStatus }}
          </p>
        </div>
      </div>
    </Panel>

    <Panel
      v-if="progress !== null || jobId !== null"
      title="Progress"
    >
      <p
        class="mb-2 text-sm text-text-2"
        role="status"
      >
        Status: {{ visibleJobStatus }} · Elapsed time: {{ elapsedTime }}
      </p>
      <ProgressBar
        :percentage="percentage"
        label="Analysis progress"
      />
      <p
        class="mt-2 text-sm text-text-2"
        role="status"
      >
        {{ progressDescription }}
      </p>
      <ol
        v-if="jobActivities.length > 0"
        class="mt-3 space-y-1 border-t border-border pt-3 text-xs text-text-3"
        aria-label="Job activity"
      >
        <li
          v-for="activity in jobActivities"
          :key="activity.report_id"
        >
          {{ activity.message }}<span v-if="activity.start_page !== null"> · pages {{ activity.start_page }}-{{ activity.end_page }}</span>
        </li>
      </ol>
      <p
        v-if="totalChunks > 0"
        class="mt-1 text-xs text-text-3"
      >
        Analysis requires {{ totalChunks }} inference requests.
      </p>
    </Panel>

    <Panel
      v-if="result !== null"
      title="Result"
    >
      <h2 class="text-base font-semibold text-text">
        Executive summary
      </h2>
      <p class="mt-1 text-sm text-text-2">
        {{ result.executiveSummary }}
      </p>

      <h2 class="mt-4 text-base font-semibold text-text">
        Vulnerabilities
      </h2>

      <EmptyState
        v-if="result.risks.length === 0"
        title="No vulnerabilities found"
        text="The model found no vulnerabilities in this document. This does not mean that none exist."
      />

      <table
        v-else
        class="w-full border-collapse text-sm"
      >
        <caption class="sr-only">
          Vulnerabilities found, with confidence and evidence pages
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
            v-for="risk in result.risks"
            :key="risk.key"
            class="border-b border-border"
          >
            <td class="px-2 py-1.5 align-top">
              <p class="font-medium text-text">
                {{ risk.title }}
              </p>
              <p class="text-text-2">
                {{ risk.description }}
              </p>
            </td>
            <td class="px-2 py-1.5 align-top">
              <StatusBadge
                :text="confidenceLabel(risk.confidence)"
                :tone="confidenceTone(risk.confidence)"
              />
            </td>
            <td class="px-2 py-1.5 align-top text-text-2">
              Pages {{ risk.evidence.pages.join(', ') }}
            </td>
          </tr>
        </tbody>
      </table>

      <div
        v-if="pendingSubmission"
        class="mt-4 flex flex-wrap items-center gap-2"
      >
        <Button
          id="retry-result"
          variant="secondary"
          @click="resendResult"
        >
          Retry sending
        </Button>
      </div>
    </Panel>

    <Panel
      v-if="comparison !== null"
      title="Comparison with previous analysis"
    >
      <dl class="grid gap-2 border border-border bg-surface-2 p-3 text-sm sm:grid-cols-3">
        <div>
          <dt class="text-text-3">
            Fields detected before
          </dt>
          <dd class="text-text">
            {{ comparison?.previous_fields ?? 0 }}
          </dd>
        </div>
        <div>
          <dt class="text-text-3">
            Fields detected now
          </dt>
          <dd class="text-text">
            {{ comparison?.current_fields ?? 0 }}
          </dd>
        </div>
        <div>
          <dt class="text-text-3">
            Fields lost
          </dt>
          <dd class="text-text">
            {{ comparison?.lost_fields ?? 0 }}
          </dd>
        </div>
      </dl>

      <InlineNotice
        v-if="comparisonNotice !== ''"
        class="mt-3"
        :message="comparisonNotice"
        tone="warning"
      />

      <InlineNotice
        v-if="comparisonWarning !== ''"
        class="mt-3"
        :message="comparisonWarning"
        tone="warning"
      />

      <div class="mt-4 grid gap-4 sm:grid-cols-3">
        <div
          v-for="group in comparisonGroups"
          :key="group.title"
        >
          <h3 class="text-sm font-semibold text-text-2">
            {{ group.title }}
          </h3>
          <ul
            v-if="group.risks.length > 0"
            class="mt-2 space-y-1 text-sm text-text-2"
          >
            <li
              v-for="risk in group.risks"
              :key="risk.key"
            >
              <span class="font-mono text-xs text-text-3">
                {{ risk.key }}
              </span>
              <span class="text-text">{{ risk.title }}</span>
              <span
                v-if="risk.data_changed"
                class="text-text-3"
              > · extracted data changed</span>
            </li>
          </ul>
          <p
            v-else
            class="mt-2 text-sm text-text-3"
          >
            None.
          </p>
        </div>
      </div>
    </Panel>

    <ModelDownloadDialog
      :open="modelDialog"
      :model-name="selectedModel?.name ?? configuration?.model ?? ''"
      :total-bytes="modelBytes"
      :downloading="modelStatus?.status === 'downloading'"
      :progress="
        modelStatus === null
          ? null
          : {percentage: modelStatus.percentage,
            downloadedBytes: modelStatus.downloadedBytes,
            totalBytes: modelStatus.totalBytes,
            remainingSeconds: modelStatus.remainingSeconds,
          }
      "
      :error="modelStatus?.error?.message ?? null"
      @close="modelDialog = false"
      @download="downloadModel"
      @retry="downloadModel"
    />
  </div>
</template>
