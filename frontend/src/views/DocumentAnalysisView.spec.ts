import { Blob as NodeBlob } from 'node:buffer'
import { IDBFactory } from 'fake-indexeddb'
import { flushPromises, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * The view that starts document analysis (HU-07) and reanalysis with the
 * current template (HU-10).
 *
 * Verify the **view flow**: it requests the template and PDF through the
 * signed URL, runs the pipeline on page text, submits the result using the
 * contract body, displays progress, and reports submission failures without
 * losing the result (SP-09).
 *
 * In reanalysis mode, verify that the job uses its dedicated endpoint and
 * that an unavailable reanalysis ends with its reason on screen (without
 * creating a job or requesting a PDF), and displays the comparison with the
 * previous analysis when the API returns it.
 *
 * The pipeline, `pdf.js`, and browser model are mocked: this tests the view's
 * decisions, not the model.
 */
const doubles = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  isModelCached: vi.fn(),
  extractPdfPages: vi.fn(),
  analyzePages: vi.fn(),
  createWebLLMAnalysisEngine: vi.fn(),
  createDeepSeekAnalysisEngine: vi.fn(),
}))

/**
 * The model store is mocked: this tests the configuration used by the view,
 * not how the store retrieves it.
 */
const modelStore = vi.hoisted(() => ({
  configuration: null as EngineConfiguration | null,
  models: [] as EngineModel[],
  loaded: true,
  loading: false,
  error: null as string | null,
  load: vi.fn(async () => {}),
}))

const testSession = vi.hoisted(() => ({
  session: { user: { id: 'user-test' } },
  profile: null,
}))

/**
 * The device capabilities are mocked: this tests the decisions of the view,
 * not the detection of the browser. The device is compatible by default, and
 * one test turns WebGPU off.
 */
const capabilitiesStore = vi.hoisted(() => ({
  hasChecked: true,
  compatible: true,
  reason: null as string | null,
  space: null,
  detect: vi.fn(async () => {}),
}))

vi.mock('@/api/supabase', () => ({
  supabase: { auth: { getSession: vi.fn(async () => ({ data: { session: null } })) } },
}))
vi.mock('@/api/client', async (importOriginal) => {
  const original = await importOriginal<typeof import('@/api/client')>()
  return {
    ...original,
    apiClient: { GET: doubles.get, POST: doubles.post },
  }
})
vi.mock('@/services/browserAnalysisEngine', async (importOriginal) => {
  const original = await importOriginal<typeof import('@/services/browserAnalysisEngine')>()
  return { ...original, isModelCached: doubles.isModelCached }
})
vi.mock('@/services/webllmAnalysisEngine', () => ({
  createWebLLMAnalysisEngine: doubles.createWebLLMAnalysisEngine,
}))
vi.mock('@/services/deepseekAnalysisEngine', () => ({
  createDeepSeekAnalysisEngine: doubles.createDeepSeekAnalysisEngine,
}))
vi.mock('@/services/analysisPipeline', async (importOriginal) => {
  const original = await importOriginal<typeof import('@/services/analysisPipeline')>()
  return { ...original, analyzePages: doubles.analyzePages }
})
vi.mock('@/services/pdfPipeline', () => ({
  extractPdfPages: doubles.extractPdfPages,
}))
vi.mock('@/stores/model', () => ({
  useModelStore: () => modelStore,
}))
vi.mock('@/stores/session', () => ({
  useSessionStore: () => testSession,
}))
vi.mock('@/stores/capabilities', () => ({
  useCapabilitiesStore: () => capabilitiesStore,
}))

import type {
  AnalysisEngine,
  AnalysisTemplate,
  AnalysisProgress,
  AnalysisResult,
} from '@/services/analysisPipeline'
import type { EngineConfiguration, EngineModel } from '@/stores/model'
import DocumentAnalysisView from '@/views/DocumentAnalysisView.vue'
import { enqueueDocument } from '@/services/analysisQueue'
import { getPendingResult, saveOfflinePackage } from '@/services/analysisOutbox'

/** What the screen receives from the pipeline. */
type AnalysisOptions = {
  template: AnalysisTemplate
  pagesPerChunk: number
  overlap: number
  temperature: number
  model: AnalysisEngine
  onProgress?: (event: AnalysisProgress) => void
}

const DOCUMENT_ID = 'd0c00000-0000-0000-0000-000000000000'
const JOB_ID = 'a0b00000-0000-0000-0000-000000000000'
const SIGNED_URL = 'https://storage.example/document.pdf?signature=abc'

const MODEL = 'Llama-3.2-3B-Instruct-q4f16_1-MLC'

const CONFIGURATION: EngineConfiguration = {
  model: MODEL,
  model_source: 'user',
  execution_mode: 'browser_local',
  context_window: 4096,
  chunk_size_pages: 3,
  chunk_size_pages_derived: true,
  overlap_pages: 1,
  temperature: 0.1,
  model_available: true,
  suggested_model: MODEL,
  can_use_suggested: true,
}

const MODELS: EngineModel[] = [
  {
    key: MODEL,
    name: 'Llama 3.2 3B',
    context_window: 4096,
    estimated_vram_mb: 2200,
    requires_shader_f16: false,
    thinking_mode: false,
    recommended_for_extraction: true,
    note: null,
    provider: 'webllm',
    status: 'active',
  },
]

/** Active template as returned by the API. */
const TEMPLATE = {
  template_id: 'e5f00000-0000-0000-0000-000000000000',
  version: 3,
  instruction: 'Extract the risks without inventing data.',
  schema: { type: 'object', properties: { category: { type: 'string' } } },
}
const TEMPLATE_RESOURCE = {
  ...TEMPLATE,
  name: 'Vulnerability report v1',
  active: true,
  organization_id: 'c41a0000-0000-0000-0000-000000000000',
  is_system: false,
}
const ALTERNATIVE_TEMPLATE = {
  ...TEMPLATE_RESOURCE,
  template_id: 'e5f00000-0000-0000-0000-000000000001',
  name: 'Prioritized summary of vulnerabilities',
  active: true,
  schema: { type: 'object', properties: { priority: { type: 'string' } } },
}
const INACTIVE_TEMPLATE = {
  ...ALTERNATIVE_TEMPLATE,
  template_id: 'e5f00000-0000-0000-0000-000000000002',
  name: 'Inactive test template',
  active: false,
}
/** The generic template every organization can read: `organization_id` is null. */
const SYSTEM_TEMPLATE = {
  ...TEMPLATE,
  template_id: 'e5f00000-0000-0000-0000-000000000003',
  name: 'Generic v1',
  version: 1,
  active: true,
  organization_id: null,
  is_system: true,
  schema: { type: 'object', properties: { risk_field_1: { type: ['string', 'null'] } } },
}

const PAGES = ['Page one text', 'Page two text']

const RISK = {
  key: 'r-1',
  title: 'Plaintext credentials',
  description: 'The document exposes a password in plaintext.',
  data: { category: 'operational' },
  evidence: { pages: [2], quote: 'Password: example-secret' },
  confidence: 'high' as const,
}

const RESULT: AnalysisResult = {
  templateId: TEMPLATE.template_id,
  templateVersion: TEMPLATE.version,
  executiveSummary: 'The document contains a plaintext credential.',
  risks: [RISK],
  blocks: [
    {
      index: 0,
      startPage: 1,
      endPage: 2,
      text: 'Page one text\nPage two text',
      summary: 'Summary of the first block.',
      risks: [RISK],
    },
  ],
}

/** The browser model: nothing is generated here. */
const ENGINE: AnalysisEngine = { generateJson: vi.fn() }

/** How the API answers when everything goes well. */
function responseOk(data: unknown): {
  data: { data: unknown }
  response: { ok: true; status: number }
  error: undefined
} {
  return { data: { data: data }, response: { ok: true, status: 200 }, error: undefined }
}

/** How the API answers when something fails. */
function responseError(
  message: string,
  code: string,
  status: number,
): {
  data: undefined
  response: { ok: false; status: number }
  error: { message: string; errors: { code: string; detail: string }[] }
} {
  return {
    data: undefined,
    response: { ok: false, status: status },
    error: { message: message, errors: [{ code: code, detail: message }] },
  }
}

/** The download URLs that were requested from the private storage. */
let downloadedUrls: string[] = []

async function mountView(mode: 'analysis' | 'reanalysis' = 'analysis'): Promise<VueWrapper> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      {
        path: '/documents/:id/analysis',
        name: 'document-analysis',
        component: DocumentAnalysisView,
      },
      {
        path: '/documents/:id/reanalysis',
        name: 'document-reanalysis',
        component: DocumentAnalysisView,
      },
      {
        path: '/documents/:id',
        name: 'document-details',
        component: { template: '<div />' },
      },
      {
        path: '/documents',
        name: 'documents',
        component: { template: '<div />' },
      },
    ],
  })
  await router.push(
    mode === 'reanalysis'
      ? `/documents/${DOCUMENT_ID}/reanalysis`
      : `/documents/${DOCUMENT_ID}/analysis`,
  )
  await router.isReady()
  const wrapper = mount(DocumentAnalysisView, { global: { plugins: [router] } })
  await flushPromises()
  return wrapper
}

/** Presses the analyze button and waits for the screen to settle. */
async function pressAnalyze(wrapper: VueWrapper): Promise<void> {
  await wrapper.find('#analyze-document').trigger('click')
  await flushPromises()
  await vi.waitFor(() => {
    const resultSent = doubles.post.mock.calls.some(
      ([route]) => route === '/api/v1/documents/{document_id}/analysis',
    )
    const errorVisible = wrapper.find('[role="alert"]').exists()
    const offlineResult = wrapper.text().includes('Analysis completed offline')
    expect(resultSent || errorVisible || offlineResult).toBe(true)
  }, { timeout: 7000 })
}

/** Presses the reanalyze button and waits for the screen to settle. */
async function pressReanalyze(wrapper: VueWrapper): Promise<void> {
  await wrapper.find('#reanalyze-document').trigger('click')
  await flushPromises()
  await vi.waitFor(() => {
    const saved = doubles.post.mock.calls.some(
      ([route]) => route === '/api/v1/documents/{document_id}/analysis',
    )
    expect(saved || wrapper.find('[role="alert"]').exists()).toBe(true)
  }, { timeout: 7000 })
}

/** The call to the pipeline, with the text and the options it received. */
function pipelineCall(): { pages: string[]; options: AnalysisOptions } {
  const call = doubles.analyzePages.mock.calls[0] as unknown[] | undefined
  const [pages, options] = call ?? []
  return {
    pages: pages as string[], options: options as AnalysisOptions,
  }
}

describe('DocumentAnalysisView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.stubGlobal('indexedDB', new IDBFactory())
    vi.stubGlobal('Blob', NodeBlob)
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)

    doubles.get.mockReset()
    doubles.post.mockReset()
    doubles.isModelCached.mockReset()
    doubles.extractPdfPages.mockReset()
    doubles.analyzePages.mockReset()
    doubles.createWebLLMAnalysisEngine.mockReset()
    doubles.createDeepSeekAnalysisEngine.mockReset()

    downloadedUrls = []
    localStorage.clear()
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) => {
        downloadedUrls.push(url)
        return {
          ok: true,
          blob: async () => new Blob([new Uint8Array([1])], { type: 'application/pdf' }),
        }
      }),
    )

    modelStore.configuration = CONFIGURATION
    modelStore.models = [...MODELS]
    modelStore.load.mockClear()

    capabilitiesStore.compatible = true
    capabilitiesStore.hasChecked = true
    capabilitiesStore.reason = null
    capabilitiesStore.detect.mockClear()

    // The API returns the visible options; the analyst picks one.
    doubles.get.mockImplementation(async (path: string) => {
      if (path === '/api/v1/documents/{document_id}') {
        return responseOk({ document_id: DOCUMENT_ID, file_name: 'report.pdf', has_file: true, total_pages: 2, state: 'queued' })
      }
      if (path === '/api/v1/templates') {
        return responseOk([TEMPLATE_RESOURCE, ALTERNATIVE_TEMPLATE, INACTIVE_TEMPLATE])
      }
      if (path === '/api/v1/templates/active') return responseOk(TEMPLATE)
      if (path === '/api/v1/documents/{document_id}/reanalyze') {
        return responseOk({ can_reanalyze: true, reason: null })
      }
      if (path === '/api/v1/documents/{document_id}/download') {
        return responseOk({ signed_url: SIGNED_URL, expires_in: 3600 })
      }
      if (path === '/api/v1/jobs/{job_id}') {
        return responseOk({
          id: JOB_ID,
          document_id: DOCUMENT_ID,
          status: 'in_progress',
          progress: 5,
          current_step: 'Extracting text',
          mode: 'browser_local',
          started_at: new Date().toISOString(),
          finished_at: null,
          duration_ms: null,
          error_message: null,
          created_at: new Date().toISOString(),
          activities: [],
        })
      }
      throw new Error(`Unstubbed route: ${path}`)
    })
    doubles.post.mockImplementation(async (path: string) => {
      if (path === '/api/v1/jobs') {
        return { ...responseOk({ id: JOB_ID, status: 'queued' }), response: { ok: true, status: 201 } }
      }
      if (path === '/api/v1/documents/{document_id}/reanalyze') {
        return {
          ...responseOk({
            job_id: JOB_ID,
            document_id: DOCUMENT_ID,
            template_id: TEMPLATE.template_id,
            template_version: TEMPLATE.version,
          }),
          response: { ok: true, status: 201 },
        }
      }
      if (path === '/api/v1/jobs/{job_id}/progress') return responseOk({ id: JOB_ID })
      return responseOk({ document_id: DOCUMENT_ID })
    })
    doubles.isModelCached.mockResolvedValue(true)
    doubles.extractPdfPages.mockResolvedValue([...PAGES])
    doubles.createWebLLMAnalysisEngine.mockResolvedValue({ model: ENGINE, close: vi.fn() })
    doubles.createDeepSeekAnalysisEngine.mockReturnValue({ model: ENGINE, close: vi.fn() })
    doubles.analyzePages.mockResolvedValue(RESULT)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
    vi.useRealTimers()
  })

  it('lists readable templates and requests the PDF through a signed URL', async () => {
    const wrapper = await mountView()

    expect(doubles.get).toHaveBeenCalledWith('/api/v1/templates')
    expect(wrapper.text()).toContain('Vulnerability report v1 · v3')
    expect(wrapper.find('#analysis-template').text()).toContain(
      'Prioritized summary of vulnerabilities · v3',
    )
    expect(wrapper.find('#analysis-template').text()).not.toContain(
      'Inactive test template',
    )

    await pressAnalyze(wrapper)

    // The PDF is requested through the signed URL: the bytes do not go through
    // the API (CA-10).
    expect(doubles.get).toHaveBeenCalledWith('/api/v1/documents/{document_id}/download', {
      params: { path: { document_id: DOCUMENT_ID } },
    })
    expect(downloadedUrls).toEqual([SIGNED_URL])
  })

  it('offers the generic system template together with the organization templates', async () => {
    const fallback = doubles.get.getMockImplementation()
    doubles.get.mockImplementation(async (path: string) => {
      if (path === '/api/v1/templates') {
        return responseOk([TEMPLATE_RESOURCE, SYSTEM_TEMPLATE, INACTIVE_TEMPLATE])
      }
      if (fallback === undefined) throw new Error(`Unstubbed route: ${path}`)
      return fallback(path)
    })

    const wrapper = await mountView()

    const options = wrapper.find('#analysis-template').text()
    expect(options).toContain('Vulnerability report v1 · v3')
    expect(options).toContain('Generic v1 · v1 · generic')
    expect(options).not.toContain('Inactive test template')
  })

  it('keeps the generic template available when the organization has no active version', async () => {
    const fallback = doubles.get.getMockImplementation()
    doubles.get.mockImplementation(async (path: string) => {
      if (path === '/api/v1/templates') {
        return responseOk([INACTIVE_TEMPLATE, SYSTEM_TEMPLATE])
      }
      if (fallback === undefined) throw new Error(`Unstubbed route: ${path}`)
      return fallback(path)
    })

    const wrapper = await mountView()

    const select = wrapper.find('#analysis-template')
    expect(select.text()).toContain('Generic v1 · v1 · generic')
    expect(select.text()).not.toContain('Inactive test template')
    // The generic version is the default when the organization offers none.
    expect((select.element as HTMLSelectElement).value).toBe(SYSTEM_TEMPLATE.template_id)
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    // The substitution is never silent: the screen says which template is used.
    const notices = wrapper.findAll('[role="status"]').map((element) => element.text())
    expect(notices.some((text) => text.includes('no active template version'))).toBe(true)
  })

  it('blocks analysis setup when the document has no archived PDF', async () => {
    doubles.get.mockImplementation(async (path: string) => {
      if (path === '/api/v1/documents/{document_id}') {
        return responseOk({ document_id: DOCUMENT_ID, file_name: 'report.pdf', has_file: false, total_pages: 2, state: 'queued' })
      }
      throw new Error(`Unexpected request: ${path}`)
    })

    const wrapper = await mountView()

    const notice = wrapper
      .findAll('p.border-warning')
      .find((element) => element.text().includes('This document has no archived PDF'))
    expect(notice).toBeDefined()
    if (notice === undefined) throw new Error('Expected the archived PDF notice')
    expect(notice.text()).toContain('This document has no archived PDF')
    expect(notice.classes()).toContain('text-warning-text')
    expect(doubles.get.mock.calls.some(([path]) => path === '/api/v1/templates')).toBe(false)
    expect(doubles.post).not.toHaveBeenCalled()
    expect(downloadedUrls).toEqual([])
  })

  it('analyzes a prepared document offline and persists its result without API requests', async () => {
    await saveOfflinePackage(
      'user-test',
      DOCUMENT_ID,
      new NodeBlob(['offline pdf'], { type: 'application/pdf' }),
      {
        templateId: TEMPLATE.template_id,
        version: TEMPLATE.version,
        instruction: TEMPLATE.instruction,
        schema: TEMPLATE.schema,
      },
      {
        key: MODEL,
        contextWindow: CONFIGURATION.context_window,
        temperature: CONFIGURATION.temperature,
        overlapPages: CONFIGURATION.overlap_pages,
      },
    )
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)

    const wrapper = await mountView()
    await vi.waitFor(() => expect(wrapper.text()).toContain('Model available on this device'))
    expect(wrapper.text()).toContain('Model available on this device')
    await pressAnalyze(wrapper)

    expect(doubles.analyzePages).toHaveBeenCalledOnce()
    expect(doubles.get).not.toHaveBeenCalled()
    expect(doubles.post).not.toHaveBeenCalled()
    expect(await getPendingResult('user-test', DOCUMENT_ID)).toMatchObject({
      result: RESULT,
    })
    expect(wrapper.text()).toContain('Analysis completed offline')
    wrapper.unmount()
  })

  it('does not require a local model download when DeepSeek is selected', async () => {
    const deepseekModel: EngineModel = {
      key: 'deepseek-chat',
      name: 'DeepSeek Chat (cloud test)',
      context_window: 65536,
      estimated_vram_mb: 0,
      requires_shader_f16: false,
      thinking_mode: false,
      recommended_for_extraction: false,
      note: 'Cloud provider',
      provider: 'deepseek',
      status: 'active',
    }
    modelStore.configuration = {
      ...CONFIGURATION,
      model: deepseekModel.key,
      context_window: deepseekModel.context_window,
    }
    modelStore.models = [deepseekModel]

    const wrapper = await mountView()

    expect(wrapper.text()).toContain('no model download is needed')
    expect(wrapper.text()).toContain('text extracted from this document will be sent to DeepSeek')
    expect(wrapper.text()).not.toContain('Model not downloaded')
    expect(wrapper.find('#analyze-document').attributes('disabled')).toBeUndefined()

    await pressAnalyze(wrapper)

    expect(doubles.isModelCached).not.toHaveBeenCalled()
    expect(doubles.createDeepSeekAnalysisEngine).toHaveBeenCalledOnce()
    expect(doubles.createWebLLMAnalysisEngine).not.toHaveBeenCalled()
  })

  it('uses the selected template for the pipeline and result', async () => {
    const wrapper = await mountView()

    await wrapper.find('#analysis-template').setValue(ALTERNATIVE_TEMPLATE.template_id)
    doubles.analyzePages.mockResolvedValue({
      ...RESULT,
      templateId: ALTERNATIVE_TEMPLATE.template_id,
      templateVersion: ALTERNATIVE_TEMPLATE.version,
    })
    await pressAnalyze(wrapper)

    const options = doubles.analyzePages.mock.calls[0]?.[1]
    expect(options?.template.templateId).toBe(ALTERNATIVE_TEMPLATE.template_id)
    expect(options?.template.schema).toEqual(ALTERNATIVE_TEMPLATE.schema)
    const submission = doubles.post.mock.calls.find(
      ([path]) => path === '/api/v1/documents/{document_id}/analysis',
    )
    expect(submission?.[1]).toMatchObject({
      body: {
        template_id: ALTERNATIVE_TEMPLATE.template_id,
        template_version: ALTERNATIVE_TEMPLATE.version,
      },
    })
  })

  it('processes queued documents sequentially and creates one job per document', async () => {
    const documents = [
      DOCUMENT_ID,
      ...Array.from({ length: 4 }, (_, index) =>
        `d0c00000-0000-0000-0000-${String(index + 2).padStart(12, '0')}`,
      ),
    ]
    documents.forEach(enqueueDocument)

    const wrapper = await mountView()
    await vi.waitFor(() => {
      expect(doubles.post.mock.calls.filter(([path]) => path === '/api/v1/documents/{document_id}/analysis'))
        .toHaveLength(5)
    }, { timeout: 10000 })

    const openings = doubles.post.mock.calls.filter(([path]) => path === '/api/v1/jobs')
    const results = doubles.post.mock.calls.filter(
      ([path]) => path === '/api/v1/documents/{document_id}/analysis',
    )
    expect(openings).toHaveLength(5)
    expect(openings.map(([, options]) => (options as { body: { document_id: string } }).body.document_id))
      .toEqual(documents)
    expect(results).toHaveLength(5)
    expect(results.map(([, options]) =>
      (options as { params: { path: { document_id: string } } }).params.path.document_id,
    )).toEqual(documents)
    expect(wrapper.text()).toContain('Analyze document')
  })

  it('passes page text, template, and model to the pipeline and submits the result', async () => {
    const wrapper = await mountView()

    await pressAnalyze(wrapper)

    const { pages, options } = pipelineCall()
    expect(pages).toEqual(PAGES)
    expect(options.template).toEqual({
      templateId: TEMPLATE.template_id,
      version: TEMPLATE.version,
      instruction: TEMPLATE.instruction,
      schema: TEMPLATE.schema,
    })
    expect(options.model).toBe(ENGINE)
    // Chunk size is derived from the model context window (CA-03).
    expect(options.pagesPerChunk).toBe(3)
    expect(options.overlap).toBe(CONFIGURATION.overlap_pages)

    // The submission uses the contract body.
    expect(doubles.post).toHaveBeenCalledWith('/api/v1/documents/{document_id}/analysis', {
      params: { path: { document_id: DOCUMENT_ID } },
      body: {
        template_id: RESULT.templateId,
        template_version: RESULT.templateVersion,
        executive_summary: RESULT.executiveSummary,
        risks: RESULT.risks.map((risk) => ({
          key: risk.key,
          title: risk.title,
          description: risk.description,
          data: risk.data,
          evidence: { pages: risk.evidence.pages, quote: risk.evidence.quote },
          confidence: risk.confidence,
        })),
        summaries: [
          {
            index: 0,
            start_page: 1,
            end_page: 2,
            summary: 'Summary of the first block.',
            structured_data: [
              {
                key: RISK.key,
                title: RISK.title,
                description: RISK.description,
                data: RISK.data,
                evidence: { pages: RISK.evidence.pages, quote: RISK.evidence.quote },
                confidence: RISK.confidence,
              },
            ],
          },
        ],
      },
    })
    // Document text is not sent; only the processed result is submitted.
    const analysisCall = doubles.post.mock.calls.find(
      ([path]) => path === '/api/v1/documents/{document_id}/analysis',
    )
    const body = analysisCall?.[1] as { body: Record<string, unknown> }
    expect(JSON.stringify(body.body)).not.toContain('Page one text')
  })

  it('shows the pipeline stages below the button without exposing extracted text', async () => {
    doubles.analyzePages.mockImplementation(
      async (_pages: string[], options: AnalysisOptions) => {
        options.onProgress?.({
          stage: 'block',
          completed: 1,
          total: 1,
          startPage: 1,
          endPage: 1,
        })
        return RESULT
      },
    )
    const wrapper = await mountView()

    await pressAnalyze(wrapper)

    // The job status comes from the API in English: the view labels it.
    expect(wrapper.text()).toContain('Status: In progress')
    const consolePanel = wrapper.find('[aria-label="Analysis console"]')
    expect(consolePanel.exists()).toBe(true)
    expect(consolePanel.text()).toContain('PDF downloaded to this device')
    expect(consolePanel.text()).toContain('Planned inference requests: 1.')
    expect(consolePanel.text()).toContain('Inference started')
    expect(consolePanel.text()).toContain('Block 1 of 1 completed')
    expect(consolePanel.text()).not.toContain('Page one text')
  })

  it('shows ongoing inference time without displaying generated text', async () => {
    doubles.analyzePages.mockImplementation(() => new Promise(() => {}))
    const wrapper = await mountView()
    vi.useFakeTimers()

    await wrapper.find('#analyze-document').trigger('click')
    await vi.advanceTimersByTimeAsync(0)
    await flushPromises()
    await vi.advanceTimersByTimeAsync(3000)
    await flushPromises()

    expect(wrapper.text()).toContain('Inference in progress: 00:03')
    expect(wrapper.text()).toContain('no response from the model yet')
    expect(wrapper.text()).not.toContain('Extracting PDF text page by page')
    expect(wrapper.text()).not.toContain('Page one text')
  })

  it('displays the current chunk and total in progress', async () => {
    // CA-09: progress is reported for each chunk, including current and total.
    doubles.analyzePages.mockImplementation(
      async (_pages: string[], options: AnalysisOptions) => {
        options.onProgress?.({
          stage: 'block',
          completed: 17,
          total: 50,
          startPage: 1,
          endPage: 2,
        })
        return RESULT
      },
    )

    const wrapper = await mountView()

    await pressAnalyze(wrapper)

    expect(wrapper.text()).toContain('Block 17 of 50 analyzed')
    const bar = wrapper.find('[role="progressbar"]')
    expect(bar.exists()).toBe(true)
    expect(bar.attributes('aria-valuenow')).toBe('33')
  })

  it('reports only the step labels the server accepts', async () => {
    // The server answers 422 to any other step, the job loses its heartbeat,
    // and the progress of the analysis is not recorded.
    doubles.analyzePages.mockImplementation(
      async (_pages: string[], options: AnalysisOptions) => {
        options.onProgress?.({ stage: 'extraction', completed: 1, total: 1 })
        options.onProgress?.({
          stage: 'block',
          completed: 2,
          total: 5,
          startPage: 1,
          endPage: 3,
        })
        options.onProgress?.({ stage: 'reduce', completed: 1, total: 2 })
        return RESULT
      },
    )

    const wrapper = await mountView()

    await pressAnalyze(wrapper)

    const reports = doubles.post.mock.calls
      .filter(([path]) => path === '/api/v1/jobs/{job_id}/progress')
      .map(([, options]) => (options as {
        body: { current_step: string; activities: { type: string }[] }
      }).body)

    expect(reports.map((body) => body.current_step))
      .toContain('Block 2 of 5 analyzed. Pages 1-3.')
    expect(reports.map((body) => body.current_step))
      .toContain('Consolidating partial summaries: 1 of 2.')
    expect(reports.some((body) => body.current_step.includes('Inference in progress'))).toBe(false)
    expect(reports.some((body) => body.current_step.includes('page by page'))).toBe(false)
    // The extraction stage is neither a block nor a consolidation: it is
    // reported once, when the text is extracted.
    const reduceReports = reports.filter((body) => body.activities[0]?.type === 'reduce')
    expect(reduceReports).toHaveLength(1)
  })

  it('reports a submission failure and allows retry without rerunning analysis', async () => {
    // SP-09: analysis is complete; only submission remains.
    doubles.post.mockImplementation(async (path: string) => {
      if (path === '/api/v1/jobs') {
        return { ...responseOk({ id: JOB_ID, status: 'queued' }), response: { ok: true, status: 201 } }
      }
      if (path === '/api/v1/jobs/{job_id}/progress') return responseOk({ id: JOB_ID })
      return responseError('Analysis does not match the template.', 'invalid_analysis', 422)
    })

    const wrapper = await mountView()

    await pressAnalyze(wrapper)

    expect(wrapper.text()).toContain('the result could not be sent')
    const retry = wrapper.find('#retry-result')
    expect(retry.exists()).toBe(true)

    await retry.trigger('click')
    await flushPromises()

    // Retry submission without rerunning analysis.
    expect(
      doubles.post.mock.calls.filter(([path]) => path === '/api/v1/documents/{document_id}/analysis'),
    ).toHaveLength(2)
    expect(doubles.analyzePages).toHaveBeenCalledTimes(1)
  })

  it('a progress-reporting failure does not show a false failure after the result was saved', async () => {
    doubles.post.mockImplementation(async (path: string) => {
      if (path === '/api/v1/jobs') {
        return { ...responseOk({ id: JOB_ID, status: 'queued' }), response: { ok: true, status: 201 } }
      }
      if (path === '/api/v1/jobs/{job_id}/progress') {
        return responseError('Progress unavailable.', 'service_unavailable', 503)
      }
      return responseOk({ document_id: DOCUMENT_ID })
    })

    const wrapper = await mountView()
    await pressAnalyze(wrapper)
    await vi.waitFor(() => {
      expect(wrapper.text()).toContain('Analysis completed and saved successfully. Returning to reports...')
    }, { timeout: 4000 })

    expect(wrapper.text()).not.toContain('the result could not be sent')
    expect(wrapper.find('#retry-result').exists()).toBe(false)
  })

  it('displays pipeline failures and does not submit a result', async () => {
    // A PDF without a text layer stops ETL; nothing is persisted.
    doubles.extractPdfPages.mockRejectedValue(
      new Error(
        'This document has no selectable text. It needs an OCR that is not available yet.',
      ),
    )

    const wrapper = await mountView()

    await pressAnalyze(wrapper)

    const notice = wrapper.find('[role="alert"]')
    expect(notice.exists()).toBe(true)
    expect(notice.text()).toContain('This document has no selectable text')
    expect(
      doubles.post.mock.calls.some(([path]) => path === '/api/v1/documents/{document_id}/analysis'),
    ).toBe(false)
  })

  it('states the WebGPU requirement and does not start the analysis without it', async () => {
    // SP-01 and Gate 7: the device cannot run the local model. The screen
    // says so before the analysis starts, and nothing is started.
    capabilitiesStore.compatible = false
    capabilitiesStore.reason = 'This browser has no WebGPU.'

    const wrapper = await mountView()

    expect(wrapper.text()).toContain('WebGPU')
    expect(wrapper.text()).toContain('cannot start here')
    expect(wrapper.find('#analyze-document').attributes('disabled')).toBeDefined()

    await wrapper.find('#analyze-document').trigger('click')
    await flushPromises()

    // Nothing was started: no job, no PDF, no pipeline.
    expect(doubles.post).not.toHaveBeenCalled()
    expect(doubles.analyzePages).not.toHaveBeenCalled()
    expect(downloadedUrls).toEqual([])
  })

  it('opens reanalysis through its dedicated endpoint instead of the jobs endpoint', async () => {
    const wrapper = await mountView('reanalysis')

    await pressReanalyze(wrapper)

    const openings = doubles.post.mock.calls.filter(
      ([path]) => path === '/api/v1/documents/{document_id}/reanalyze',
    )
    expect(openings).toHaveLength(1)
    expect(doubles.post.mock.calls.some(([path]) => path === '/api/v1/jobs')).toBe(false)

    // Reanalysis does not ask the user for the file: the PDF is downloaded
    // from private storage through its signed URL (CA-01).
    expect(doubles.get).toHaveBeenCalledWith('/api/v1/documents/{document_id}/download', {
      params: { path: { document_id: DOCUMENT_ID } },
    })
    expect(downloadedUrls).toEqual([SIGNED_URL])
  })

  it('does not open a job or download the PDF when reanalysis is unavailable', async () => {
    doubles.get.mockImplementation(async (path: string) => {
      if (path === '/api/v1/documents/{document_id}') {
        return responseOk({ document_id: DOCUMENT_ID, file_name: 'report.pdf', has_file: true, total_pages: 2, state: 'completed' })
      }
      if (path === '/api/v1/templates') {
        return responseOk([TEMPLATE_RESOURCE, ALTERNATIVE_TEMPLATE, INACTIVE_TEMPLATE])
      }
      if (path === '/api/v1/templates/active') return responseOk(TEMPLATE)
      if (path === '/api/v1/documents/{document_id}/reanalyze') {
        return responseOk({ can_reanalyze: false, reason: 'template_unchanged' })
      }
      throw new Error(`Unstubbed route: ${path}`)
    })

    const wrapper = await mountView('reanalysis')

    expect(wrapper.text()).toContain('The template did not change since the previous analysis')
    expect(
      doubles.post.mock.calls.some(
        ([path]) => path === '/api/v1/documents/{document_id}/reanalyze',
      ),
    ).toBe(false)
    expect(doubles.get.mock.calls.some(([path]) => path === '/api/v1/documents/{document_id}/download')).toBe(false)
    expect(downloadedUrls).toEqual([])
    // The button is disabled because there is nothing to reanalyze.
    expect(wrapper.find('#reanalyze-document').attributes('disabled')).toBeDefined()
  })

  it('shows the prior-analysis comparison when the API returns one', async () => {
    doubles.post.mockImplementation(async (path: string) => {
      if (path === '/api/v1/jobs') {
        return { ...responseOk({ id: JOB_ID, status: 'queued' }), response: { ok: true, status: 201 } }
      }
      if (path === '/api/v1/documents/{document_id}/reanalyze') {
        return {
          ...responseOk({
            job_id: JOB_ID,
            document_id: DOCUMENT_ID,
            template_id: TEMPLATE.template_id,
            template_version: TEMPLATE.version,
          }),
          response: { ok: true, status: 201 },
        }
      }
      if (path === '/api/v1/jobs/{job_id}/progress') return responseOk({ id: JOB_ID })
      if (path === '/api/v1/documents/{document_id}/analysis') {
        return responseOk({
          document_id: DOCUMENT_ID,
          executive_summary: 'The document contains a plaintext credential.',
          total_chunks: 1,
          comparison: {
            previous_fields: 5,
            current_fields: 3,
            lost_fields: 2,
            persisting: [{ key: 'r-a', title: 'Persisting risk', data_changed: false }],
            new: [{ key: 'r-c', title: 'New risk', data_changed: false }],
            disappeared: [
              { key: 'r-d', title: 'Risk that disappeared', data_changed: false },
            ],
            notice: 'Reanalysis detected 2 fewer fields than the previous analysis.',
            template_warning:
              'The templates differ: the risks were extracted using different criteria.',
          },
        })
      }
      return responseOk({ document_id: DOCUMENT_ID })
    })

    const wrapper = await mountView('reanalysis')

    await pressReanalyze(wrapper)

    expect(wrapper.text()).toContain('Comparison with previous analysis')
    expect(wrapper.text()).toContain('Fields detected before')
    expect(wrapper.text()).toContain('Fields detected now')
    expect(wrapper.text()).toContain('Fields lost')
    expect(wrapper.text()).toContain('Persisting risk')
    expect(wrapper.text()).toContain('New risk')
    expect(wrapper.text()).toContain('Risk that disappeared')
    expect(wrapper.text()).toContain('Reanalysis detected 2 fewer fields than the previous analysis.')
    expect(wrapper.text()).toContain('The templates differ: the risks were extracted using different criteria.')
  })
})
