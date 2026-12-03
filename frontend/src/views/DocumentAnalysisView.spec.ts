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
const dobles = vi.hoisted(() => ({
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
const tiendaMotor = vi.hoisted(() => ({
  configuracion: null as EngineConfiguration | null,
  modelos: [] as EngineModel[],
  cargados: true,
  loading: false,
  error: null as string | null,
  cargar: vi.fn(async () => {}),
}))

const sessionDePrueba = vi.hoisted(() => ({
  session: { user: { id: 'user-test' } },
  profile: null,
}))

vi.mock('@/api/supabase', () => ({
  supabase: { auth: { getSession: vi.fn(async () => ({ data: { session: null } })) } },
}))
vi.mock('@/api/client', async (importOriginal) => {
  const original = await importOriginal<typeof import('@/api/client')>()
  return {
    ...original,
    apiClient: { GET: dobles.get, POST: dobles.post },
  }
})
vi.mock('@/services/browserAnalysisEngine', async (importOriginal) => {
  const original = await importOriginal<typeof import('@/services/browserAnalysisEngine')>()
  return { ...original, isModelCached: dobles.isModelCached }
})
vi.mock('@/services/webllmAnalysisEngine', () => ({
  createWebLLMAnalysisEngine: dobles.createWebLLMAnalysisEngine,
}))
vi.mock('@/services/deepseekAnalysisEngine', () => ({
  createDeepSeekAnalysisEngine: dobles.createDeepSeekAnalysisEngine,
}))
vi.mock('@/services/analysisPipeline', async (importOriginal) => {
  const original = await importOriginal<typeof import('@/services/analysisPipeline')>()
  return { ...original, analyzePages: dobles.analyzePages }
})
vi.mock('@/services/pdfPipeline', () => ({
  extractPdfPages: dobles.extractPdfPages,
}))
vi.mock('@/stores/model', () => ({
  useModelStore: () => tiendaMotor,
}))
vi.mock('@/stores/session', () => ({
  useSessionStore: () => sessionDePrueba,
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

/** Lo que la pantalla recibe del pipeline. */
type OpcionesDeAnalisis = {
  plantilla: AnalysisTemplate
  pagesPerChunk: number
  solapamiento: number
  temperatura: number
  model: AnalysisEngine
  alProgresar?: (evento: AnalysisProgress) => void
}

const DOCUMENTO_ID = 'd0c00000-0000-0000-0000-000000000000'
const TRABAJO_ID = 'a0b00000-0000-0000-0000-000000000000'
const SIGNED_URL = 'https://storage.example/document.pdf?signature=abc'

const MODELO = 'Llama-3.2-3B-Instruct-q4f16_1-MLC'

const CONFIGURACION: EngineConfiguration = {
  model: MODELO,
  model_source: 'usuario',
  execution_mode: 'browser_local',
  context_window: 4096,
  chunk_size_pages: 3,
  chunk_size_pages_derived: true,
  overlap_pages: 1,
  temperature: 0.1,
  model_available: true,
  suggested_model: MODELO,
  can_use_suggested: true,
}

const MODELOS: EngineModel[] = [
  {
    key: MODELO,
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
const PLANTILLA = {
  template_id: 'e5f00000-0000-0000-0000-000000000000',
  version: 3,
  instruction: 'Extrae los risks sin inventar datos.',
  schema: { type: 'object', properties: { category: { type: 'string' } } },
}
const PLANTILLA_RESOURCE = {
  ...PLANTILLA,
  name: 'Informe de vulnerabilidades v1',
  active: true,
  organization_id: 'c41a0000-0000-0000-0000-000000000000',
  is_system: false,
}
const PLANTILLA_ALTERNATIVA = {
  ...PLANTILLA_RESOURCE,
  template_id: 'e5f00000-0000-0000-0000-000000000001',
  name: 'Resumen priorizado de vulnerabilidades',
  active: true,
  schema: { type: 'object', properties: { prioridad: { type: 'string' } } },
}
const PLANTILLA_INACTIVA = {
  ...PLANTILLA_ALTERNATIVA,
  template_id: 'e5f00000-0000-0000-0000-000000000002',
  name: 'Inactive test template',
  active: false,
}

const PAGES = ['Page one text', 'Page two text']

const RIESGO = {
  clave: 'r-1',
  titulo: 'Plaintext credentials',
  descripcion: 'The document exposes a password in plaintext.',
  datos: { category: 'operational' },
  evidencia: { paginas: [2], cita: 'Password: example-secret' },
  confidence: 'alta' as const,
}

const RESULTADO: AnalysisResult = {
  plantillaId: PLANTILLA.template_id,
  plantillaVersion: PLANTILLA.version,
  resumenEjecutivo: 'The document contains a plaintext credential.',
  risks: [RIESGO],
  bloques: [
    {
      indice: 0,
      paginaInicio: 1,
      paginaFin: 2,
      texto: 'Page one text\nPage two text',
      resumen: 'Summary of the first block.',
      risks: [RIESGO],
    },
  ],
}

/** El modelo del navegador: aqui no se genera nada. */
const MOTOR: AnalysisEngine = { generarJson: vi.fn() }

/** Como responde la API cuando todo va bien. */
function responseOk(datos: unknown): {
  data: { data: unknown }
  response: { ok: true; status: number }
  error: undefined
} {
  return { data: { data: datos }, response: { ok: true, status: 200 }, error: undefined }
}

/** Como responde la API cuando algo falla. */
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

/** Las URLs de descarga que se pidieron al storage privado. */
let urlsDescargadas: string[] = []

async function montar(modo: 'analisis' | 'reanalysis' = 'analisis'): Promise<VueWrapper> {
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
    modo === 'reanalysis'
      ? `/documents/${DOCUMENTO_ID}/reanalysis`
      : `/documents/${DOCUMENTO_ID}/analysis`,
  )
  await router.isReady()
  const wrapper = mount(DocumentAnalysisView, { global: { plugins: [router] } })
  await flushPromises()
  return wrapper
}

/** Pulsa el boton de analizar y espera a que la pantalla se quede quieta. */
async function pulsaAnalizar(wrapper: VueWrapper): Promise<void> {
  await wrapper.find('#analizar-documento').trigger('click')
  await flushPromises()
  await vi.waitFor(() => {
    const resultadoEnviado = dobles.post.mock.calls.some(
      ([route]) => route === '/api/v1/documents/{document_id}/analysis',
    )
    const errorVisible = wrapper.find('[role="alert"]').exists()
    const resultadoOffline = wrapper.text().includes('Analysis completed offline')
    expect(resultadoEnviado || errorVisible || resultadoOffline).toBe(true)
  }, { timeout: 7000 })
}

/** Pulsa el boton de reanalizar y espera a que la pantalla se quede quieta. */
async function pulsaReanalizar(wrapper: VueWrapper): Promise<void> {
  await wrapper.find('#reanalizar-documento').trigger('click')
  await flushPromises()
  await vi.waitFor(() => {
    const saved = dobles.post.mock.calls.some(
      ([route]) => route === '/api/v1/documents/{document_id}/analysis',
    )
    expect(saved || wrapper.find('[role="alert"]').exists()).toBe(true)
  }, { timeout: 7000 })
}

/** La llamada al pipeline, con el texto y las opciones que recibio. */
function llamadaAlPipeline(): { paginas: string[]; opciones: OpcionesDeAnalisis } {
  const llamada = dobles.analyzePages.mock.calls[0] as unknown[] | undefined
  const [paginas, opciones] = llamada ?? []
  return {
    paginas: paginas as string[],opciones: opciones as OpcionesDeAnalisis,
  }
}

describe('DocumentAnalysisView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.stubGlobal('indexedDB', new IDBFactory())
    vi.stubGlobal('Blob', NodeBlob)
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)

    dobles.get.mockReset()
    dobles.post.mockReset()
    dobles.isModelCached.mockReset()
    dobles.extractPdfPages.mockReset()
    dobles.analyzePages.mockReset()
    dobles.createWebLLMAnalysisEngine.mockReset()
    dobles.createDeepSeekAnalysisEngine.mockReset()

    urlsDescargadas = []
    localStorage.clear()
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) => {
        urlsDescargadas.push(url)
        return {
          ok: true,
          blob: async () => new Blob([new Uint8Array([1])], { type: 'application/pdf' }),
        }
      }),
    )

    tiendaMotor.configuracion = CONFIGURACION
    tiendaMotor.modelos = [...MODELOS]
    tiendaMotor.cargar.mockClear()

    // La API entrega las opciones visibles; el analist escoge una.
    dobles.get.mockImplementation(async (path: string) => {
      if (path === '/api/v1/documents/{document_id}') {
        return responseOk({ document_id: DOCUMENTO_ID, file_name: 'report.pdf', has_file: true, total_pages: 2, state: 'queued' })
      }
      if (path === '/api/v1/templates') {
        return responseOk([PLANTILLA_RESOURCE, PLANTILLA_ALTERNATIVA, PLANTILLA_INACTIVA])
      }
      if (path === '/api/v1/templates/active') return responseOk(PLANTILLA)
      if (path === '/api/v1/documents/{document_id}/reanalyze') {
        return responseOk({ can_reanalyze: true, motivo: null })
      }
      if (path === '/api/v1/documents/{document_id}/download') {
        return responseOk({ signed_url: SIGNED_URL, expires_in: 3600 })
      }
      if (path === '/api/v1/jobs/{job_id}') {
        return responseOk({
          id: TRABAJO_ID,
          document_id: DOCUMENTO_ID,
          state: 'en_proceso',
          progress: 5,
          current_step: 'Extracting text',
          modo: 'navegador_local',
          iniciado_en: new Date().toISOString(),
          finalizado_en: null,
          duracion_ms: null,
          error_message: null,
          creado_en: new Date().toISOString(),
          actividades: [],
        })
      }
      throw new Error(`Ruta sin stub: ${path}`)
    })
    dobles.post.mockImplementation(async (path: string) => {
      if (path === '/api/v1/jobs') {
        return { ...responseOk({ id: TRABAJO_ID, status: 'en_cola', progreso: 0 }), response: { ok: true, status: 201 } }
      }
      if (path === '/api/v1/documents/{document_id}/reanalyze') {
        return {
          ...responseOk({
            trabajo_id: TRABAJO_ID,
            document_id: DOCUMENTO_ID,
            template_id: PLANTILLA.template_id,
            template_version: PLANTILLA.version,
          }),
          response: { ok: true, status: 201 },
        }
      }
      if (path === '/api/v1/jobs/{job_id}/progress') return responseOk({ id: TRABAJO_ID })
      return responseOk({ document_id: DOCUMENTO_ID })
    })
    dobles.isModelCached.mockResolvedValue(true)
  dobles.extractPdfPages.mockResolvedValue([...PAGES])
    dobles.createWebLLMAnalysisEngine.mockResolvedValue({ model: MOTOR, cerrar: vi.fn() })
    dobles.createDeepSeekAnalysisEngine.mockReturnValue({ model: MOTOR, cerrar: vi.fn() })
    dobles.analyzePages.mockResolvedValue(RESULTADO)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
    vi.useRealTimers()
  })

  it('lists readable templates and requests the PDF through a signed URL', async () => {
    const wrapper = await montar()

    expect(dobles.get).toHaveBeenCalledWith('/api/v1/templates')
    expect(wrapper.text()).toContain('Informe de vulnerabilidades v1 · v3')
    expect(wrapper.find('#plantilla-analisis').text()).toContain(
      'Resumen priorizado de vulnerabilidades · v3',
    )
    expect(wrapper.find('#plantilla-analisis').text()).not.toContain(
      'Inactive test template',
    )

    await pulsaAnalizar(wrapper)

    // El PDF se pide por la URL firmada: los bytes no pasan por la API (CA-10).
    expect(dobles.get).toHaveBeenCalledWith('/api/v1/documents/{document_id}/download', {
      params: { path: { document_id: DOCUMENTO_ID } },
    })
    expect(urlsDescargadas).toEqual([SIGNED_URL])
  })

  it('blocks analysis setup when the document has no archived PDF', async () => {
    dobles.get.mockImplementation(async (path: string) => {
      if (path === '/api/v1/documents/{document_id}') {
        return responseOk({ document_id: DOCUMENTO_ID, file_name: 'report.pdf', has_file: false, total_pages: 2, state: 'queued' })
      }
      throw new Error(`Unexpected request: ${path}`)
    })

    const wrapper = await montar()

    const notice = wrapper
      .findAll('p.border-warning')
      .find((element) => element.text().includes('This document has no archived PDF'))
    expect(notice).toBeDefined()
    if (notice === undefined) throw new Error('Expected the archived PDF notice')
    expect(notice.text()).toContain('This document has no archived PDF')
    expect(notice.classes()).toContain('text-warning-text')
    expect(dobles.get.mock.calls.some(([path]) => path === '/api/v1/templates')).toBe(false)
    expect(dobles.post).not.toHaveBeenCalled()
    expect(urlsDescargadas).toEqual([])
  })

  it('analyzes a prepared document offline and persists its result without API requests', async () => {
    await saveOfflinePackage(
      'user-test',
      DOCUMENTO_ID,
      new NodeBlob(['offline pdf'], { type: 'application/pdf' }),
      {
        templateId: PLANTILLA.template_id,
        version: PLANTILLA.version,
        instruction: PLANTILLA.instruction,
        schema: PLANTILLA.schema,
      },
      {
        key: MODELO,
        contextWindow: CONFIGURACION.context_window,
        temperature: CONFIGURACION.temperature,
        overlapPages: CONFIGURACION.overlap_pages,
      },
    )
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)

    const wrapper = await montar()
    await vi.waitFor(() => expect(wrapper.text()).toContain('Model available on this device'))
    expect(wrapper.text()).toContain('Model available on this device')
    await pulsaAnalizar(wrapper)

    expect(dobles.analyzePages).toHaveBeenCalledOnce()
    expect(dobles.get).not.toHaveBeenCalled()
    expect(dobles.post).not.toHaveBeenCalled()
    expect(await getPendingResult('user-test', DOCUMENTO_ID)).toMatchObject({
      result: RESULTADO,
    })
    expect(wrapper.text()).toContain('Analysis completed offline')
    wrapper.unmount()
  })

  it('does not require a local model download when DeepSeek is selected', async () => {
    const modeloDeepseek: EngineModel = {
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
    tiendaMotor.configuracion = {
      ...CONFIGURACION,
      model: modeloDeepseek.key,
      context_window: modeloDeepseek.context_window,
    }
    tiendaMotor.modelos = [modeloDeepseek]

    const wrapper = await montar()

    expect(wrapper.text()).toContain('no modelo download is needed')
    expect(wrapper.text()).toContain('text extracted from this document will be sent to DeepSeek')
    expect(wrapper.text()).not.toContain('Model not downloaded')
    expect(wrapper.find('#analizar-documento').attributes('disabled')).toBeUndefined()

    await pulsaAnalizar(wrapper)

    expect(dobles.isModelCached).not.toHaveBeenCalled()
    expect(dobles.createDeepSeekAnalysisEngine).toHaveBeenCalledOnce()
    expect(dobles.createWebLLMAnalysisEngine).not.toHaveBeenCalled()
  })

  it('uses the selected template for the pipeline and result', async () => {
    const wrapper = await montar()

    await wrapper.find('#plantilla-analisis').setValue(PLANTILLA_ALTERNATIVA.template_id)
    dobles.analyzePages.mockResolvedValue({
      ...RESULTADO,
      plantillaId: PLANTILLA_ALTERNATIVA.template_id,
      plantillaVersion: PLANTILLA_ALTERNATIVA.version,
    })
    await pulsaAnalizar(wrapper)

    const opciones = dobles.analyzePages.mock.calls[0]?.[1]
    expect(opciones?.plantilla.plantillaId).toBe(PLANTILLA_ALTERNATIVA.template_id)
    expect(opciones?.plantilla.esquema).toEqual(PLANTILLA_ALTERNATIVA.schema)
    const envio = dobles.post.mock.calls.find(
      ([path]) => path === '/api/v1/documents/{document_id}/analysis',
    )
    expect(envio?.[1]).toMatchObject({
      body: {
        template_id: PLANTILLA_ALTERNATIVA.template_id,
        template_version: PLANTILLA_ALTERNATIVA.version,
      },
    })
  })

  it('processes queued documents sequentially and creates one job per document', async () => {
    const documentos = [
      DOCUMENTO_ID,
      ...Array.from({ length: 4 }, (_, indice) =>
        `d0c00000-0000-0000-0000-${String(indice + 2).padStart(12, '0')}`,
      ),
    ]
    documentos.forEach(enqueueDocument)

    const wrapper = await montar()
    await vi.waitFor(() => {
      expect(dobles.post.mock.calls.filter(([path]) => path === '/api/v1/documents/{document_id}/analysis'))
        .toHaveLength(5)
    }, { timeout: 10000 })

    const aperturas = dobles.post.mock.calls.filter(([path]) => path === '/api/v1/jobs')
    const resultados = dobles.post.mock.calls.filter(
      ([path]) => path === '/api/v1/documents/{document_id}/analysis',
    )
    expect(aperturas).toHaveLength(5)
    expect(aperturas.map(([, opciones]) => (opciones as { body: { document_id: string } }).body.document_id))
      .toEqual(documentos)
    expect(resultados).toHaveLength(5)
    expect(resultados.map(([, opciones]) =>
      (opciones as { params: { path: { document_id: string } } }).params.path.document_id,
    )).toEqual(documentos)
    expect(wrapper.text()).toContain('Analyze document')
  })

  it('passes page text, template, and model to the pipeline and submits the result', async () => {
    const wrapper = await montar()

    await pulsaAnalizar(wrapper)

    const { paginas, opciones } = llamadaAlPipeline()
    expect(paginas).toEqual(PAGES)
    expect(opciones.plantilla).toEqual({
      plantillaId: PLANTILLA.template_id,
      version: PLANTILLA.version,
      instruccion: PLANTILLA.instruction,
      esquema: PLANTILLA.schema,
    })
    expect(opciones.model).toBe(MOTOR)
    // Chunk size is derived from the model context window (CA-03).
    expect(opciones.pagesPerChunk).toBe(3)
    expect(opciones.solapamiento).toBe(CONFIGURACION.overlap_pages)

    // The submission uses the contract body.
    expect(dobles.post).toHaveBeenCalledWith('/api/v1/documents/{document_id}/analysis', {
      params: { path: { document_id: DOCUMENTO_ID } },
      body: {
        template_id: RESULTADO.plantillaId,
        template_version: RESULTADO.plantillaVersion,
        executive_summary: RESULTADO.resumenEjecutivo,
        risks: RESULTADO.risks.map((risk) => ({
          key: risk.clave,
          title: risk.titulo,
          description: risk.descripcion,
          data: risk.datos,
          evidence: { pages: risk.evidencia.paginas, quote: risk.evidencia.cita },
          confidence: risk.confidence,
        })),
        summaries: [
          {
            index: 0,
            startPage: 1,
            endPage: 2,
            summary: 'Summary of the first block.',
            risks: [
              {
                key: RIESGO.clave,
                title: RIESGO.titulo,
                description: RIESGO.descripcion,
                data: RIESGO.datos,
                evidence: { pages: RIESGO.evidencia.paginas, quote: RIESGO.evidencia.cita },
                confidence: RIESGO.confidence,
              },
            ],
          },
        ],
      },
    })
    // Document text is not sent; only the processed result is submitted.
    const llamadaAnalisis = dobles.post.mock.calls.find(
      ([path]) => path === '/api/v1/documents/{document_id}/analysis',
    )
    const body = llamadaAnalisis?.[1] as { body: Record<string, unknown> }
    expect(JSON.stringify(body.body)).not.toContain('Page one text')
  })

  it('shows pipeline stages below the button without exposing extracted text', async () => {
    dobles.analyzePages.mockImplementation(
      async (_paginas: string[],opciones: OpcionesDeAnalisis) => {
        opciones.alProgresar?.({
          etapa: 'bloque',
          completados: 1,
          total: 1,
          paginaInicio: 1,
          paginaFin: 1,
        })
        return RESULTADO
      },
    )
    const wrapper = await montar()

    await pulsaAnalizar(wrapper)

    const consola = wrapper.find('[aria-label="Analysis console"]')
    expect(consola.exists()).toBe(true)
    expect(consola.text()).toContain('PDF downloaded to this device')
    expect(consola.text()).toContain('Planned inference requests: 1.')
    expect(consola.text()).toContain('Inference started')
    expect(consola.text()).toContain('Block 1 of 1 completed')
    expect(consola.text()).not.toContain('Page one text')
  })

  it('shows ongoing inference time without displaying generated text', async () => {
    dobles.analyzePages.mockImplementation(() => new Promise(() => {}))
    const wrapper = await montar()
    vi.useFakeTimers()

    await wrapper.find('#analizar-documento').trigger('click')
    await vi.advanceTimersByTimeAsync(0)
    await flushPromises()
    await vi.advanceTimersByTimeAsync(3000)
    await flushPromises()

    expect(wrapper.text()).toContain('Inference in progress: 00:03')
    expect(wrapper.text()).toContain('no model response')
    expect(wrapper.text()).not.toContain('Extracting PDF text page by page')
    expect(wrapper.text()).not.toContain('Page one text')
  })

  it('displays the current chunk and total in progress', async () => {
    // CA-09: progress is reported for each chunk, including current and total.
    dobles.analyzePages.mockImplementation(
      async (_paginas: string[],opciones: OpcionesDeAnalisis) => {
        opciones.alProgresar?.({
          etapa: 'bloque',
          completados: 17,
          total: 50,
          paginaInicio: 1,
          paginaFin: 2,
        })
        return RESULTADO
      },
    )

    const wrapper = await montar()

    await pulsaAnalizar(wrapper)

    expect(wrapper.text()).toContain('Block 17 of 50 analyzed')
    const barra = wrapper.find('[role="progressbar"]')
    expect(barra.exists()).toBe(true)
    expect(barra.attributes('aria-valuenow')).toBe('33')
  })

  it('reports a submission failure and allows retry without rerunning analysis', async () => {
    // SP-09: analysis is complete; only submission remains.
    dobles.post.mockImplementation(async (path: string) => {
      if (path === '/api/v1/jobs') {
        return { ...responseOk({ id: TRABAJO_ID, status: 'en_cola', progreso: 0 }), response: { ok: true, status: 201 } }
      }
      if (path === '/api/v1/jobs/{job_id}/progress') return responseOk({ id: TRABAJO_ID })
      return responseError('Analysis does not match the template.', 'analisis_invalido', 422)
    })

    const wrapper = await montar()

    await pulsaAnalizar(wrapper)

    expect(wrapper.text()).toContain('the result could not be sent')
    const retry = wrapper.find('#retry-result')
    expect(retry.exists()).toBe(true)

    await retry.trigger('click')
    await flushPromises()

    // Retry submission without rerunning analysis.
    expect(
      dobles.post.mock.calls.filter(([path]) => path === '/api/v1/documents/{document_id}/analysis'),
    ).toHaveLength(2)
    expect(dobles.analyzePages).toHaveBeenCalledTimes(1)
  })

  it('a progress-reporting failure does not show a false failure after the result was saved', async () => {
    dobles.post.mockImplementation(async (path: string) => {
      if (path === '/api/v1/jobs') {
        return { ...responseOk({ id: TRABAJO_ID, status: 'en_cola', progreso: 0 }), response: { ok: true, status: 201 } }
      }
      if (path === '/api/v1/jobs/{job_id}/progress') {
        return responseError('Progress unavailable.', 'no_disponible', 503)
      }
      return responseOk({ document_id: DOCUMENTO_ID })
    })

    const wrapper = await montar()
    await pulsaAnalizar(wrapper)
    await vi.waitFor(() => {
      expect(wrapper.text()).toContain('Analysis completed and saved successfully. Returning to reports...')
    }, { timeout: 4000 })

    expect(wrapper.text()).not.toContain('the result could not be sent')
    expect(wrapper.find('#reenviar-result').exists()).toBe(false)
  })

  it('displays pipeline failures and does not submit a result', async () => {
    // A PDF without a text layer stops ETL; nothing is persisted.
    dobles.extractPdfPages.mockRejectedValue(
      new Error(
        'This document has no selectable text. It needs an OCR that is not available yet.',
      ),
    )

    const wrapper = await montar()

    await pulsaAnalizar(wrapper)

    const notice = wrapper.find('[role="alert"]')
    expect(notice.exists()).toBe(true)
    expect(notice.text()).toContain('This document has no selectable text')
    expect(
      dobles.post.mock.calls.some(([path]) => path === '/api/v1/documents/{document_id}/analysis'),
    ).toBe(false)
  })

  it('opens reanalysis through its dedicated endpoint instead of the jobs endpoint', async () => {
    const wrapper = await montar('reanalysis')

    await pulsaReanalizar(wrapper)

    const aperturas = dobles.post.mock.calls.filter(
      ([path]) => path === '/api/v1/documents/{document_id}/reanalyze',
    )
    expect(aperturas).toHaveLength(1)
    expect(dobles.post.mock.calls.some(([path]) => path === '/api/v1/jobs')).toBe(false)

    // Reanalysis does not ask the user for the file: the PDF is downloaded
    // from private storage through its signed URL (CA-01).
    expect(dobles.get).toHaveBeenCalledWith('/api/v1/documents/{document_id}/download', {
      params: { path: { document_id: DOCUMENTO_ID } },
    })
    expect(urlsDescargadas).toEqual([SIGNED_URL])
  })

  it('does not open a job or download the PDF when reanalysis is unavailable', async () => {
    dobles.get.mockImplementation(async (path: string) => {
      if (path === '/api/v1/documents/{document_id}') {
        return responseOk({ document_id: DOCUMENTO_ID, file_name: 'report.pdf', has_file: true, total_pages: 2, state: 'completed' })
      }
      if (path === '/api/v1/templates') {
        return responseOk([PLANTILLA_RESOURCE, PLANTILLA_ALTERNATIVA, PLANTILLA_INACTIVA])
      }
       if (path === '/api/v1/templates/active') return responseOk(PLANTILLA)
       if (path === '/api/v1/documents/{document_id}/reanalyze') {
        return responseOk({ se_puede_reanalizar: false, motivo: 'template_unchanged' })
      }
      throw new Error(`Ruta sin stub: ${path}`)
    })

    const wrapper = await montar('reanalysis')

    expect(wrapper.text()).toContain('The template did not change since the previous analysis')
    expect(
      dobles.post.mock.calls.some(
        ([path]) => path === '/api/v1/documents/{document_id}/reanalyze',
      ),
    ).toBe(false)
    expect(dobles.get.mock.calls.some(([path]) => path === '/api/v1/documents/{document_id}/download')).toBe(false)
    expect(urlsDescargadas).toEqual([])
    // The button is disabled because there is nothing to reanalyze.
    expect(wrapper.find('#reanalizar-documento').attributes('disabled')).toBeDefined()
  })

  it('shows the prior-analysis comparison when the API returns one', async () => {
    dobles.post.mockImplementation(async (path: string) => {
      if (path === '/api/v1/jobs') {
        return { ...responseOk({ id: TRABAJO_ID, status: 'en_cola', progreso: 0 }), response: { ok: true, status: 201 } }
      }
      if (path === '/api/v1/documents/{document_id}/reanalyze') {
        return {
          ...responseOk({
            trabajo_id: TRABAJO_ID,
            document_id: DOCUMENTO_ID,
            template_id: PLANTILLA.template_id,
            template_version: PLANTILLA.version,
          }),
          response: { ok: true, status: 201 },
        }
      }
      if (path === '/api/v1/jobs/{job_id}/progress') return responseOk({ id: TRABAJO_ID })
      if (path === '/api/v1/documents/{document_id}/analysis') {
        return responseOk({
          document_id: DOCUMENTO_ID,
            executive_summary: 'The document contains a plaintext credential.',
            total_chunks: 1,
            comparacion: {
            fields_detected_previous: 5,
            fields_detected_current: 3,
            fields_lost: 2,
            persisten: [{ key: 'r-a', title: 'Riesgo que persiste', datos_cambiaron: false }],
            nuevos: [{ key: 'r-c', title: 'New risk', datos_cambiaron: false }],
            desaparecidos: [
              { key: 'r-d', title: 'Risk that disappeared', datos_cambiaron: false },
            ],
            aviso: 'Reanalysis detected 2 fewer fields than the previous analysis.',
            template_warning:
              'The templates differ: the risks were extracted using different criteria.',
          },
        })
      }
      return responseOk({ document_id: DOCUMENTO_ID })
    })

    const wrapper = await montar('reanalysis')

    await pulsaReanalizar(wrapper)

    expect(wrapper.text()).toContain('Comparison with previous analysis')
    expect(wrapper.text()).toContain('Fields detected before')
    expect(wrapper.text()).toContain('Fields detected now')
    expect(wrapper.text()).toContain('Fields lost')
    expect(wrapper.text()).toContain('Riesgo que persiste')
    expect(wrapper.text()).toContain('New risk')
    expect(wrapper.text()).toContain('Risk that disappeared')
    expect(wrapper.text()).toContain('Reanalysis detected 2 fewer fields than the previous analysis.')
    expect(wrapper.text()).toContain('The templates differ: the risks were extracted using different criteria.')
  })
})
