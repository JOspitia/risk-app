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
import { createDeepSeekAnalysisEngine } from '@/services/deepseekAnalysisEngine'
import { bytesDeModelo, isModelCached } from '@/services/browserAnalysisEngine'
import {
  analyzePages,
  calculateMapInputTokenBudget,
  countInferenceBlocks,
  type AnalysisEngine,
  type AnalysisTemplate,
  type AnalysisProgress,
  type Riesgo,
  type AnalysisResult,
} from '@/services/analysisPipeline'
import { extractPdfPages } from '@/services/pdfPipeline'
import { cleanPageText } from '@/services/textPipeline'
import {
  evaluateReanalysis,
  readAnalysisComparison,
  type ComparacionAnalisis,
  type EstadoReanalisis,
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
const modeloStore = useModelStore()
const downloads = useDownloadsStore()
const capabilities = useCapabilitiesStore()
const session = useSessionStore()

/** Current view phase. */
type Fase = 'preparando' | 'listo' | 'analizando' | 'enviando' | 'terminado'

const fase = ref<Fase>('preparando')
const documentHasArchivedFile = ref(false)
/** View mode: analysis (HU-07) or reanalysis (HU-10). */
const esReanalisis = computed(() => route.name === 'document-reanalysis')
/** Active template: analysis instruction and schema. */
const plantilla = ref<AnalysisTemplate | null>(null)
const paqueteOffline = ref<OfflineAnalysisPackage | null>(null)
const paqueteOfflineGuardado = ref(false)
const enLinea = ref(navigator.onLine)
const templatesDisponibles = ref<Template[]>([])
const plantillaSeleccionadaId = ref('')
/** Latest error message, displayed in the view rather than a toast. */
const error = ref<string | null>(null)
const messageExito = ref<string | null>(null)
/** Notice tone: a submission failure is a warning, not an error. */
const tonoError = ref<'error' | 'warning'>('error')
/** Latest progress event reported by the pipeline. */
const progreso = ref<AnalysisProgress | null>(null)
/** Displayed percentage; it never decreases (CA-09). */
const porcentaje = ref(0)
const trabajoId = ref<string | null>(null)
const tiempoTranscurrido = ref('00:00')
const statusTrabajo = ref<string | null>(null)
const actividadesTrabajo = ref<Array<{
  id_reporte: string
  tipo: string
  message: string | null
  pagina_inicio: number | null
  pagina_fin: number | null
  duracion_ms: number | null
  creado_en: string
}>>([])
let temporizadorTrabajo: ReturnType<typeof setInterval> | null = null
let temporizadorRedireccion: ReturnType<typeof setTimeout> | null = null
let colaDeReportes: Promise<void> = Promise.resolve()
/** Analysis result, once complete. */
const resultado = ref<AnalysisResult | null>(null)
/**
  * Comparison with the previous analysis, when returned by the API.
 *
  * It is **informational**: it alerts but does not block or roll back (S8).
  * No comparison is shown for the document's first analysis.
 */
const comparacion = ref<ComparacionAnalisis | null>(null)
/** Analysis completed, but the result could not be submitted (SP-09). */
const envioPendiente = ref(false)
/** Whether the model is on this device; `null` until checked. */
const modeloListo = ref<boolean | null>(null)
/** Whether the model download dialog is open. */
const dialogoModelo = ref(false)
/** Number of document chunks, shown before starting. */
const totalDeBloques = ref(0)
/** Eventos sanitizados: nunca incluyen el prompt ni la salida del modelo. */
const eventosConsola = ref<string[]>(['Console ready. Document content is not displayed here.'])
const inferenciaEnCurso = ref(false)
const segundosInferencia = ref(0)
let temporizadorInferencia: ReturnType<typeof setInterval> | null = null

const statusInferencia = computed(() => {
  if (!inferenciaEnCurso.value) return null
  const minutos = String(Math.floor(segundosInferencia.value / 60)).padStart(2, '0')
  const segundos = String(segundosInferencia.value % 60).padStart(2, '0')
  return `Inference in progress: ${minutos}:${segundos}; no model response. The timer measures waiting time, not generated tokens. Each request has a 2-minute limit.`
})

function registrarEventoConsola(message: string): void {
  const hora = new Date().toLocaleTimeString('en-US', { hour12: false })
  eventosConsola.value = [...eventosConsola.value, `[${hora}] ${message}`].slice(-30)
}

/** Document being analyzed, identified by the route. */
const documentoId = computed(() => {
  const valor = route.params['id']
  if (Array.isArray(valor)) return valor[0] ?? ''
  return valor ?? ''
})

/** The modelo configuration determines the modelo and chunk size. */
const configuracion = computed(() => {
  if (modeloStore.configuracion !== null) {
    return {
      modelo: modeloStore.configuracion.model,
      ventana_contexto: modeloStore.configuracion.context_window,
      overlap_paginas: modeloStore.configuracion.overlap_pages,
      temperatura: modeloStore.configuracion.temperature,
    }
  }
  const offlineModel = paqueteOffline.value?.model
  return offlineModel === undefined ? null : {
    modelo: offlineModel.key,
    ventana_contexto: offlineModel.contextWindow,
    overlap_paginas: offlineModel.overlapPages,
    temperatura: offlineModel.temperature,
  }
})

/** El modelo elegido, en el roleCatalog. */
const modeloEnCatalogo = computed(
  () => modeloStore.modelos.find((unModelo) => unModelo.key === configuracion.value?.modelo) ?? null,
)
const usaProveedorExterno = computed(() => modeloEnCatalogo.value?.provider === 'deepseek')

/** Los bytes que ocupa el modelo en el equipo. */
const bytesDelModelo = computed(() => bytesDeModelo(modeloEnCatalogo.value?.estimated_vram_mb ?? 0))

/** El status del modelo en este equipo. */
const statusDelModelo = computed(() =>
  configuracion.value === null ? null : downloads.statusDe(configuracion.value.modelo),
)

/** Las paginas por bloque: las deriva la ventana de contexto (CA-03). */
const pagesPerChunkDelModelo = computed(() =>
  configuracion.value === null ? 0 : pagesPerChunk(configuracion.value.ventana_contexto),
)

/** Analysis is available when a template and selected model are available. */
const puedeAnalizar = computed(
  () => fase.value === 'listo' && plantilla.value !== null
    && (documentHasArchivedFile.value || paqueteOffline.value !== null)
    && (usaProveedorExterno.value || modeloListo.value === true),
)

/** Lo que esta haciendo el pipeline ahora mismo. */
const descripcionProgreso = computed(() => {
  if (statusInferencia.value !== null) return statusInferencia.value
  const evento = progreso.value
  if (evento === null) return ''
  switch (evento.etapa) {
    case 'extraccion':
      return 'Extracting PDF text page by page on this device.'
    case 'bloque':
      return `Block ${evento.completados} of ${evento.total} analyzed. Pages ${evento.paginaInicio}-${evento.paginaFin}.`
    case 'reduce':
      return `Consolidating partial summaries: ${evento.completados} of ${evento.total}.`
    default:
      return ''
  }
})

/** El texto de un error cualquiera. */
function messageDe(fallo: unknown, porDefecto: string): string {
  return fallo instanceof Error ? fallo.message : porDefecto
}

onMounted(() => {
  window.addEventListener('online', actualizarEstadoDeRed)
  window.addEventListener('offline', actualizarEstadoDeRed)
  window.addEventListener('online', reintentarPendientes)
  void preparar()
})

watch(documentoId, (nuevo, anterior) => {
  if (nuevo !== anterior) void preparar()
})

onUnmounted(() => {
  window.removeEventListener('online', actualizarEstadoDeRed)
  window.removeEventListener('offline', actualizarEstadoDeRed)
  window.removeEventListener('online', reintentarPendientes)
  detenerTemporizadorInferencia()
  detenerPollingTrabajo()
  if (temporizadorRedireccion !== null) clearTimeout(temporizadorRedireccion)
})

/**
 * Prepara el analisis: configuracion, plantilla y modelo.
 *
 * El PDF **no** se pide aqui: se pide cuando el analisis empieza, para que
 * el documento no se descargue del storage si al final no se analiza.
 *
 * In reanalysis mode, first verify that the document can be
 * reanalizar (S5): si no se puede, el motivo se muestra en pantalla y el
 * flujo termina, sin abrir trabajo y sin descargar el PDF.
 */
async function preparar(): Promise<void> {
  fase.value = 'preparando'
  documentHasArchivedFile.value = false
  error.value = null
  paqueteOffline.value = null
  paqueteOfflineGuardado.value = false
  try {
    const userId = session.session?.user.id
    if (userId === undefined) throw new Error('The authenticated user could not be identified.')
    if (navigator.onLine) {
      const documentResponse = await apiClient.GET('/api/v1/documents/{document_id}', {
        params: { path: { document_id: documentoId.value } },
      })
      if (!documentResponse.response.ok) {
        throw errorFromResponse(documentResponse.error, documentResponse.response.status)
      }
      if (documentResponse.data?.data?.has_file !== true) {
        tonoError.value = 'warning'
        error.value = 'This document has no archived PDF. Return to Documents and retry the upload before analyzing it.'
        return
      }
      documentHasArchivedFile.value = true
    }
    if (!navigator.onLine) {
      if (esReanalisis.value) throw new Error('Reanalysis requires a connection. Only prepared first-time analyses are available offline.')
      const savedPackage = await getOfflinePackage(userId, documentoId.value)
      if (savedPackage === null) {
        throw new Error('This document is not prepared for offline analysis. Connect and prepare it first.')
      }
      paqueteOffline.value = savedPackage
      plantilla.value = {
        plantillaId: savedPackage.template.templateId,
        version: savedPackage.template.version,
        instruccion: savedPackage.template.instruction,
        esquema: savedPackage.template.schema,
      }
      plantillaSeleccionadaId.value = savedPackage.template.templateId
      modeloListo.value = await isModelCached(savedPackage.model.key)
      if (!modeloListo.value) throw new Error('The modelo for this offline package is no longer available on this device.')
      const pending = await getPendingResult(userId, documentoId.value)
      if (pending !== null) {
        resultado.value = pending.result
        envioPendiente.value = true
        fase.value = 'terminado'
        return
      }
      fase.value = 'listo'
      return
    }
    await modeloStore.cargar()
    if (modeloStore.configuracion === null) {
      throw new Error(
        'Could not load modelo configuration. Check your connection and try again.',
      )
    }
    await capabilities.detect()
    const templatesVisibles = await listTemplates()
const templatesOrganizacion = templatesVisibles.filter((opcion) => !opcion.isSystemTemplate)
    const grupoDisponible = templatesOrganizacion.length > 0
      ? templatesOrganizacion
      : templatesVisibles.filter((opcion) => opcion.isSystemTemplate)
    templatesDisponibles.value = grupoDisponible.filter((opcion) => opcion.activa)
    if (esReanalisis.value) {
      plantilla.value = await pedirLparseTemplate()
      plantillaSeleccionadaId.value = plantilla.value.plantillaId
    } else {
      const predeterminada =
        templatesDisponibles.value.find((opcion) => opcion.activa && !opcion.isSystemTemplate) ??
        templatesDisponibles.value.find((opcion) => opcion.activa) ??
        templatesDisponibles.value[0]
      if (predeterminada === undefined) {
        throw new Error('No active template versions are available for analysis.')
      }
      seleccionarTemplate(predeterminada.plantilla_id)
    }
    modeloListo.value = modeloEnCatalogo.value?.provider === 'deepseek'
      ? true
      : await isModelCached(modeloStore.configuracion.model)
    if (esReanalisis.value) {
      const status = await pedirElEstadoDeReanalisis()
      if (!status.sePuede) {
// Without reanalysis, there is no job or PDF: keep the reason on screen and
// stop the flow here.
        tonoError.value = 'warning'
        error.value = status.message ?? 'This document cannot be reanalyzed.'
        return
      }
    }
    fase.value = 'listo'
    paqueteOfflineGuardado.value = (await getOfflinePackage(userId, documentoId.value)) !== null
    const pending = await getPendingResult(userId, documentoId.value)
    if (pending !== null) {
      resultado.value = pending.result
      envioPendiente.value = true
      fase.value = 'terminado'
    }
    if (!esReanalisis.value && getNextQueuedDocument() === documentoId.value) void analizar()
  } catch (fallo) {
    tonoError.value = 'error'
    error.value = messageDe(fallo, 'Could not prepare document analysis.')
  }
}

/** La eleccion del analisis es local al documento; no activa la plantilla global. */
function seleccionarTemplate(plantillaId: string): void {
  plantillaSeleccionadaId.value = plantillaId
  const seleccionada = templatesDisponibles.value.find(
    (opcion) => opcion.plantilla_id === plantillaId,
  )
  plantilla.value = seleccionada === undefined
    ? null
    : {
        plantillaId: seleccionada.plantilla_id,
        version: seleccionada.version,
        instruccion: seleccionada.instruccion,
        esquema: seleccionada.esquema,
      }
}

const textoTemplateSeleccionada = computed(() => {
  const seleccionada = templatesDisponibles.value.find(
    (opcion) => opcion.plantilla_id === plantilla.value?.plantillaId,
  )
  return seleccionada === undefined
    ? (plantilla.value?.plantillaId ?? 'No template selected')
    : `${seleccionada.nombre} · v${seleccionada.version}`
})

const opcionesTemplate = computed(() =>
  templatesDisponibles.value.map((opcion) => ({
    value: opcion.plantilla_id,
    text: `${opcion.nombre} · v${opcion.version}${opcion.activa ? ' · activa' : ''}`,
  })),
)

/**
 * Reanalysis status: whether it is available and why not.
 *
 * Es una consulta de solo lectura: la UI decide si ofrece la accion (CA-04)
 * sin depender de la consulta de resultados.
 */
async function pedirElEstadoDeReanalisis(): Promise<EstadoReanalisis> {
  const response = await apiClient.GET('/api/v1/documents/{document_id}/reanalyze', {
    params: { path: { document_id: documentoId.value } },
  })
  if (!response.response.ok) {
    throw errorFromResponse(response.error, response.response.status)
  }
  return evaluateReanalysis(response.data?.data)
}

/** La plantilla activa: la instruccion y el esquema los decide el servidor. */
async function pedirLparseTemplate(): Promise<AnalysisTemplate> {
  const response = await apiClient.GET('/api/v1/templates/active', {})
  if (!response.response.ok) {
    throw errorFromResponse(response.error, response.response.status)
  }
  const datos = response.data?.data
  if (datos === null || datos === undefined) {
    throw new Error('The API did not return the active template.')
  }
  return {
    plantillaId: datos.template_id,
    version: datos.version,
    instruccion: datos.instruction,
    esquema: datos.schema,
  }
}

/**
 * El PDF, en este equipo.
 *
 * Se pide la URL firmada y se descarga del storage privado: los
 * bytes **no** van a la API (CA-10). La request con contenido del documento
 * es la del resultado ya procesado.
 */
async function pedirElPdf(): Promise<File> {
  if (paqueteOffline.value !== null) {
    return new File([paqueteOffline.value.pdf], 'document.pdf', { type: 'application/pdf' })
  }
  const response = await apiClient.GET('/api/v1/documents/{document_id}/download', {
    params: { path: { document_id: documentoId.value } },
  })
  if (!response.response.ok) {
    throw errorFromResponse(response.error, response.response.status)
  }
  const datos = response.data?.data
  if (datos === null || datos === undefined) {
    throw new Error('The API did not return a document download URL.')
  }
  const descarga = await fetch(datos.signed_url)
  if (!descarga.ok) {
    throw new Error('Could not download the PDF from private storage.')
  }
  const bytes = await descarga.blob()
  return new File([bytes], 'document.pdf', { type: 'application/pdf' })
}

/**
 * Start an analysis or reanalysis job.
 *
 * Reanalysis **does not** use `POST /api/v1/jobs`; it has its own endpoint,
 * que comprueba las precondiciones del documento (archivado, sin trabajo
 * vivo, con analisis anterior y con la plantilla vigente distinta) y abre un
 * trabajo de tipo `reanalysis` (ADR-48). El trabajo del analisis anterior no
 * se toca.
 */
async function abrirElTrabajo(): Promise<{ id: string; status: string }> {
  if (esReanalisis.value) {
    const apertura = await apiClient.POST('/api/v1/documents/{document_id}/reanalyze', {
      params: { path: { document_id: documentoId.value } },
    })
    if (!apertura.response.ok) {
      throw errorFromResponse(apertura.error, apertura.response.status)
    }
    const datos = apertura.data?.data
    if (datos === null || datos === undefined) {
      throw new Error('The API did not return the reanalysis job.')
    }
    return { id: datos.trabajo_id, status: 'en_cola' }
  }
  const apertura = await apiClient.POST('/api/v1/jobs', {
    body: { document_id: documentoId.value },
  })
  if (!apertura.response.ok) {
    throw errorFromResponse(apertura.error, apertura.response.status)
  }
  const trabajo = apertura.data?.data
  if (trabajo === null || trabajo === undefined) {
    throw new Error('The API did not return the job.')
  }
  return { id: trabajo.id, status: trabajo.status }
}

/**
 * Corre el pipeline y envia el resultado.
 *
 * El orden es el de la HU: el PDF, el texto, los bloques, el mapa y el
 * reduce, y al final el envio.
 */
async function analizar(): Promise<void> {
  if (!puedeAnalizar.value) return
  const config = configuracion.value
  const plantillaActiva = plantilla.value
  if (config === null || plantillaActiva === null) return

  error.value = null
  resultado.value = null
  comparacion.value = null
  envioPendiente.value = false
  progreso.value = null
  porcentaje.value = 0
  totalDeBloques.value = 0
  eventosConsola.value = []
  registrarEventoConsola(
    esReanalisis.value ? 'Reanalysis started on this device.' : 'Analysis started on this device.',
  )
  fase.value = 'analizando'

// Local engines must be downloaded. A remote proveedor uses no device storage
// and is not checked against the Cache API.
  const modeloConfigurado = modeloStore.modelos.find((item) => item.key === config.modelo)
  if (modeloConfigurado?.provider !== 'deepseek' && !(await isModelCached(config.modelo))) {
    modeloListo.value = false
    fase.value = 'listo'
    tonoError.value = 'warning'
    error.value =
      'The modelo is not on this device. Download it to analyze this document; it only needs to be downloaded once.'
    dialogoModelo.value = true
    return
  }

  if (navigator.onLine && paqueteOffline.value === null) {
    try {
      const trabajo = await abrirElTrabajo()
      trabajoId.value = trabajo.id
      statusTrabajo.value = trabajo.status
      await reportarTrabajo(0, 'Analysis started', 'extraccion', 'Analysis queued.')
      iniciarPollingTrabajo()
    } catch (fallo) {
      tonoError.value = 'error'
      error.value = messageDe(fallo, 'Could not start analysis tracking.')
      fase.value = 'listo'
      return
    }
  }

  let modeloDelNavegador: { model: AnalysisEngine; cerrar: () => void } | null = null
  try {
// 1. The PDF on this device.
    registrarEventoConsola('Requesting the PDF from private storage.')
    const archivo = await pedirElPdf()
    registrarEventoConsola('PDF downloaded to this device.')
// 2. Extract text page by page.
    const paginas = await extractPdfPages(archivo)
    const texto = paginas.map(cleanPageText)
    registrarEventoConsola(`Text extracted locally: ${paginas.length} pages.`)
    await reportarTrabajo(5, 'Extracting text', 'extraccion', 'Text extracted locally.')
// 3. Create chunks using the size derived from the modelo's context window.
    const bloquesPorBloque = pagesPerChunk(config.ventana_contexto)
    const tokensDisponiblesEntrada = calculateMapInputTokenBudget(
      config.ventana_contexto,
      plantillaActiva,
    )
    totalDeBloques.value = countInferenceBlocks(
      texto,
      bloquesPorBloque,
      config.overlap_paginas,
      tokensDisponiblesEntrada,
    )
    registrarEventoConsola(`Planned inference requests: ${totalDeBloques.value}.`)
// 4. Run map and reduce with the browser engine.
    modeloDelNavegador = modeloConfigurado?.provider === 'deepseek'
      ? createDeepSeekAnalysisEngine()
      : await createWebLLMAnalysisEngine(config.modelo)
    registrarEventoConsola(modeloConfigurado?.provider === 'deepseek'
      ? 'Warning: document text is being sent to DeepSeek for cloud inference.'
      : 'Local modelo ready. Inference started; generating and validating JSON.')
    iniciarTemporizadorInferencia()
    const salida = await analyzePages(texto, {
      plantilla: plantillaActiva,
      pagesPerChunk: bloquesPorBloque,
      solapamiento: config.overlap_paginas,
      tokensDisponiblesEntrada,
      temperatura: config.temperatura,
      model: modeloDelNavegador.model,
      alProgresar: registrarProgreso,
    })
    resultado.value = salida
    registrarEventoConsola('Inference completed and output validated.')
    const userId = session.session?.user.id
    if (userId === undefined) throw new Error('The authenticated user could not be identified.')
    await savePendingResult(userId, documentoId.value, salida)
    if (!navigator.onLine) {
      envioPendiente.value = true
      fase.value = 'terminado'
      messageExito.value = 'Analysis completed offline. The result is saved on this device and will be sent when the connection returns.'
      await deleteOfflinePackage(userId, documentoId.value)
      paqueteOfflineGuardado.value = false
      return
    }
// 5. Submit the results: the only request containing document content.
    fase.value = 'enviando'
    registrarEventoConsola('Sending only the processed result to the server.')
    await enviarElResultado(salida)
    await deletePendingResult(userId, documentoId.value)
    await deleteOfflinePackage(userId, documentoId.value)
    paqueteOfflineGuardado.value = false
    await esperarReportes()
    envioPendiente.value = false
    fase.value = 'terminado'
    registrarEventoConsola(
      esReanalisis.value
        ? 'Reanalysis completed and results saved.'
        : 'Analysis completed and results saved.',
    )
    const esCabezaDeCola =
      !esReanalisis.value && getNextQueuedDocument() === documentoId.value
    const siguiente = esCabezaDeCola
      ? completeQueuedDocument(documentoId.value)
      : null
    if (siguiente !== null) {
      await router.push({ name: 'document-analysis', params: { id: siguiente } })
    } else {
      messageExito.value = esReanalisis.value
        ? 'Reanalysis completed and saved successfully. Returning to reports...'
        : 'Analysis completed and saved successfully. Returning to reports...'
      temporizadorRedireccion = setTimeout(() => {
        void router.push({ name: 'documents' })
      }, 1200)
    }
  } catch (fallo) {
// A submission failure is not an analysis failure: the local result exists;
// it still needs to be sent (SP-09).
    if (resultado.value !== null) {
      const userId = session.session?.user.id
      if (userId !== undefined) {
        try {
          await savePendingResult(userId, documentoId.value, resultado.value)
        } catch {
          error.value = 'The analysis finished, but this device could not save the result locally. Keep this tab open and retry sending.'
        }
      }
      envioPendiente.value = true
      tonoError.value = 'warning'
      error.value =
        'Analysis completed on this device, but the result could not be sent. Retry sending without running the analysis again.'
    } else {
      if (trabajoId.value !== null) {
        void reportarTrabajo(
          porcentaje.value,
          'Analysis stopped',
          'persistencia',
          'Analysis ended with an error.',
          'error',
          'Analysis failed in the browser.',
        )
      }
      tonoError.value = 'error'
      error.value = messageDe(fallo, 'Could not complete document analysis.')
      registrarEventoConsola('Analysis stopped. See the error details above.')
    }
    fase.value = resultado.value === null ? 'listo' : 'terminado'
  } finally {
    detenerTemporizadorInferencia()
// Always close the engine; otherwise the Web Worker remains active on the
// device and the next analysis cannot start.
    modeloDelNavegador?.cerrar()
  }
}

function iniciarTemporizadorInferencia(): void {
  detenerTemporizadorInferencia()
  segundosInferencia.value = 0
  inferenciaEnCurso.value = true
  temporizadorInferencia = setInterval(() => {
    segundosInferencia.value += 1
  }, 1000)
}

function detenerTemporizadorInferencia(): void {
  if (temporizadorInferencia !== null) clearInterval(temporizadorInferencia)
  temporizadorInferencia = null
  inferenciaEnCurso.value = false
}

/** Registra el avance del pipeline. El porcentaje nunca baja. */
function registrarProgreso(evento: AnalysisProgress): void {
  progreso.value = evento
  if (evento.etapa === 'bloque') {
    registrarEventoConsola(
      `Block ${evento.completados} of ${evento.total} completed (pages ${evento.paginaInicio}-${evento.paginaFin}).`,
    )
  } else if (evento.etapa === 'reduce') {
    registrarEventoConsola(`Consolidation: ${evento.completados} of ${evento.total}.`)
  }
  const avance = evento.total > 0
    ? evento.etapa === 'bloque'
      ? Math.floor(5 + (evento.completados * 85) / evento.total)
      : Math.floor(90 + (evento.completados * 8) / evento.total)
    : 0
  if (avance > porcentaje.value) porcentaje.value = avance
  const tipo = evento.etapa === 'bloque' ? 'bloque' : 'reduce'
  const message = evento.etapa === 'bloque'
     ? `Block ${evento.completados} of ${evento.total} completed.`
     : `Consolidation ${evento.completados} of ${evento.total}.`
  colaDeReportes = colaDeReportes.then(() => reportarTrabajo(
    porcentaje.value,
    descripcionProgreso.value,
    tipo,
    message,
    'en_proceso',
    undefined,
    evento.paginaInicio,
    evento.paginaFin,
  ))
}

async function reportarTrabajo(
  avance: number,paso: string,tipo: 'extraccion' | 'bloque' | 'reduce' | 'persistencia',
  message: string,
  status: 'en_proceso' | 'error' = 'en_proceso',
  errorMensaje?: string,
  paginaInicio?: number,
  paginaFin?: number,
): Promise<void> {
  const id = trabajoId.value
  if (id === null) return
  const actividad = {
    report_id: crypto.randomUUID(),
    tipo: tipo,
    message: message,
    ...(paginaInicio === undefined ? {} : { start_page: paginaInicio }),
    ...(paginaFin === undefined ? {} : { end_page: paginaFin }),
  }
  const activityType = {
    extraccion: 'extraction',
    bloque: 'chunk',
    reduce: 'reduce',
    persistencia: 'persistence',
  } as const satisfies Record<typeof tipo, 'extraction' | 'chunk' | 'reduce' | 'persistence'>
  const tipoApi = activityType[tipo]
  for (let intento = 0; intento < 3; intento += 1) {
    try {
      const response = await apiClient.POST('/api/v1/jobs/{job_id}/progress', {
        params: { path: { job_id: id } },
        body: {
          status: status === 'en_proceso' ? 'in_progress' : status,
          progress: avance,
          current_step: paso,
          error_message: errorMensaje ?? null,
          activities: [{ report_id: actividad.report_id, type: tipoApi, message: actividad.message, ...(paginaInicio === undefined ? {} : { start_page: paginaInicio }), ...(paginaFin === undefined ? {} : { end_page: paginaFin }) }],
        },
      })
      if (response.response.ok) return
    } catch {
// Retry this operation; analysis results do not depend on the progress channel.
    }
    if (intento < 2) await new Promise((resolver) => setTimeout(resolver, 250 * (intento + 1)))
  }
// Persisting the result is the source of truth for analysis success. A failed
// auxiliary progress report must not turn a persisted analysis into a false
// submission error.
  registrarEventoConsola('Progress update could not be reported; analysis continues.')
}

async function esperarReportes(): Promise<void> {
  await colaDeReportes
}

function toApiRisk(risk: Riesgo) {
  return {
    key: risk.clave,
    title: risk.titulo,
    description: risk.descripcion,
    data: risk.datos,
    evidence: { pages: risk.evidencia.paginas, quote: risk.evidencia.cita },
    confidence: risk.confidence,
  }
}

function iniciarPollingTrabajo(): void {
  detenerPollingTrabajo()
  void consultarTrabajo()
  temporizadorTrabajo = setInterval(() => void consultarTrabajo(), 2000)
}

function detenerPollingTrabajo(): void {
  if (temporizadorTrabajo !== null) clearInterval(temporizadorTrabajo)
  temporizadorTrabajo = null
}

async function consultarTrabajo(): Promise<void> {
  const id = trabajoId.value
  if (id === null) return
  try {
    const response = await apiClient.GET('/api/v1/jobs/{job_id}', {
      params: { path: { job_id: id } },
    })
    if (!response.response.ok) return
    const trabajo = response.data?.data
    if (trabajo === null || trabajo === undefined) return
    statusTrabajo.value = trabajo.status
    porcentaje.value = Math.max(porcentaje.value, trabajo.progress)
    const segundos = Math.floor((trabajo.duration_ms ?? 0) / 1000)
    tiempoTranscurrido.value = `${String(Math.floor(segundos / 60)).padStart(2, '0')}:${String(Math.max(0, segundos % 60)).padStart(2, '0')}`
    actividadesTrabajo.value = (trabajo.activities ?? []).map((activity) => ({
      id_reporte: activity.report_id,tipo: activity.type,
      message: activity.message,
      pagina_inicio: activity.start_page,
      pagina_fin: activity.end_page,
      duracion_ms: activity.duration_ms,
      creado_en: activity.created_at,
    }))
    if (!['queued', 'in_progress'].includes(trabajo.status)) detenerPollingTrabajo()
  } catch {
// Analysis continues in the Worker; the next cycle retries the read.
  }
}

/**
 * Envia el resultado del analisis.
 *
 * Lo que se manda es el resultado ya procesado: el texto del documento no
 * viaja (CA-10). El backend lo valida todo otra vez (CA-05).
 */
async function enviarElResultado(salida: AnalysisResult): Promise<void> {
  const response = await apiClient.POST('/api/v1/documents/{document_id}/analysis', {
    params: { path: { document_id: documentoId.value } },
    body: {
// The API contract uses camelCase (defined by `RegistrarAnalisisRequest`).
      template_id: salida.plantillaId,
      template_version: salida.plantillaVersion,
      executive_summary: salida.resumenEjecutivo,
      risks: salida.risks.map(toApiRisk),
      summaries: salida.bloques.map((bloque) => ({
        index: bloque.indice,
        startPage: bloque.paginaInicio,
        endPage: bloque.paginaFin,
        summary: bloque.resumen,
        risks: bloque.risks.map(toApiRisk),
      })),
    },
  })
  if (!response.response.ok) {
    throw errorFromResponse(response.error, response.response.status)
  }
// The API returns the comparison with the previous analysis in the same
// resource (ADR-49). It is **informational**: it does not block or roll back.
  comparacion.value = readAnalysisComparison(response.data?.data)
}

/** Reintenta el envio del resultado, sin volver a analizar (SP-09). */
async function reenviarElResultado(): Promise<void> {
  if (resultado.value === null) return
  fase.value = 'enviando'
  error.value = null
  try {
    await enviarElResultado(resultado.value)
    const userId = session.session?.user.id
    if (userId !== undefined) {
      await deletePendingResult(userId, documentoId.value)
      await deleteOfflinePackage(userId, documentoId.value)
      paqueteOfflineGuardado.value = false
    }
    envioPendiente.value = false
    fase.value = 'terminado'
  } catch {
    envioPendiente.value = true
    tonoError.value = 'warning'
    error.value =
      'The result still cannot be sent. Check your connection and try again.'
    fase.value = 'terminado'
  }
}

async function prepararParaUsoSinConexion(): Promise<void> {
  const userId = session.session?.user.id
  const config = configuracion.value
  const selectedTemplate = plantilla.value
  if (!navigator.onLine || userId === undefined || config === null || selectedTemplate === null) return
  if (usaProveedorExterno.value) {
    error.value = 'Cloud models cannot be used for offline analysis.'
    tonoError.value = 'warning'
    return
  }
  error.value = null
  try {
    await navigator.storage?.persist()
    const pdf = await pedirElPdf()
    await saveOfflinePackage(
      userId,
      documentoId.value,
      pdf,
      {
        templateId: selectedTemplate.plantillaId,
        version: selectedTemplate.version,
        instruction: selectedTemplate.instruccion,
        schema: selectedTemplate.esquema,
      },
      {
        key: config.modelo,
        contextWindow: config.ventana_contexto,
        temperature: config.temperatura,
        overlapPages: config.overlap_paginas,
      },
    )
    paqueteOffline.value = await getOfflinePackage(userId, documentoId.value)
    paqueteOfflineGuardado.value = true
    messageExito.value = 'This document is ready for offline analysis on this device.'
  } catch (fallo) {
    tonoError.value = 'error'
    error.value = messageDe(fallo, 'Could not prepare this document for offline analysis.')
  }
}

function reintentarPendientes(): void {
  const userId = session.session?.user.id
  if (userId === undefined) return
  void syncPendingResults(userId).then(async () => {
    const pending = await getPendingResult(userId, documentoId.value)
    if (pending === null && envioPendiente.value) {
      envioPendiente.value = false
      messageExito.value = 'The pending analysis result was sent to the server.'
    }
  })
}

function actualizarEstadoDeRed(): void {
  enLinea.value = navigator.onLine
}

/** Descarga el modelo en este equipo (HU-05). */
async function descargarElModelo(): Promise<void> {
  const config = modeloStore.configuracion
  if (config === null || usaProveedorExterno.value) return
  await downloads.descargar(
    config.model,
    bytesDelModelo.value,
    undefined,
    capabilities.espacio?.libreMb,
  )
  modeloListo.value = await isModelCached(config.model)
  if (modeloListo.value) {
    dialogoModelo.value = false
    error.value = null
  }
}

/** Returns the badge tone for a risk's confidence level. */
function confidenceTone(confidence: string): 'success' | 'warning' | 'neutro' {
  if (confidence === 'alta' || confidence === 'high') return 'success'
  if (confidence === 'media' || confidence === 'medium') return 'warning'
  return 'neutro'
}

/** El texto del boton principal: segun el modo y la fase de la pantalla. */
const textoDelButton = computed(() => {
  const enCurso = fase.value === 'analizando' || fase.value === 'enviando'
  if (esReanalisis.value) return enCurso ? 'Reanalyzing...' : 'Reanalyze document'
  return enCurso ? 'Analyzing...' : 'Analyze document'
})

const statusTrabajoVisible = computed(() => {
  const etiquetas: Record<string, string> = {
    en_cola: 'Queued',
    en_proceso: 'In progress',
    completado: 'Completed',
    error: 'Error',
    cancelado: 'Canceled',
    interrumpido: 'Interrupted',
  }
  return statusTrabajo.value ? etiquetas[statusTrabajo.value] ?? statusTrabajo.value : 'Preparing'
})

/**
 * Los tres grupos de la comparacion, para mostrarlos en la misma forma.
 *
 * Persisten, nuevos y desaparecidos: la comparacion la calcula el servidor
 * y aqui solo se ordena para la pantalla.
 */
const gruposDeComparacion = computed(() => {
  const comparacionActual = comparacion.value
  if (comparacionActual === null) return []
  return [
    { titulo: 'Unchanged', risks: comparacionActual.persisten },
    { titulo: 'New', risks: comparacionActual.nuevos },
    { titulo: 'No longer detected', risks: comparacionActual.desaparecidos },
  ]
})

/** El aviso de la caida de hallazgos, vacio cuando no hay aviso. */
const avisoDeComparacion = computed(() => comparacion.value?.aviso ?? '')

/** La advertencia de templates distintas, vacia cuando no hay. */
const advertenciaDeComparacion = computed(
  () => comparacion.value?.advertencia_plantilla ?? '',
)
</script>

<template>
  <div class="space-y-6">
    <header class="border-b border-border pb-4">
      <h1 class="text-xl font-semibold text-text">
        {{ esReanalisis ? 'Reanalyze document' : 'Analyze document' }}
      </h1>
      <p class="mt-1 text-sm text-text-3">
        <template v-if="esReanalisis">
          Analyze the document again with the current template.
        </template>
        <template v-else>
          <template v-if="usaProveedorExterno">
            Text is sent to DeepSeek for cloud analysis. Use synthetic or non-confidential documents only.
          </template>
          <template v-else>
            Analysis runs on this device. The document never leaves this device.
          </template>
        </template>
      </p>
    </header>

    <Panel :title="esReanalisis ? 'Reanalysis' : 'Setup'">
      <div class="space-y-4">
        <p class="text-sm text-text-2">
          <template v-if="esReanalisis">
            Reanalysis processes the document again with the current template. It takes as long as an analysis.
          </template>
          <template v-else>
            <template v-if="usaProveedorExterno">
              The analysis runs on DeepSeek; no modelo download is needed. Progress is shown here.
            </template>
            <template v-else>
              A 100-page document takes minutes, not seconds. The modelo runs on this device, and progress is shown here.
            </template>
          </template>
        </p>

        <InlineNotice
          v-if="usaProveedorExterno"
          message="Privacy warning: text extracted from this document will be sent to DeepSeek, an external service. Use synthetic or non-confidential documents only."
          tone="warning"
        />

        <InlineNotice
          v-if="!esReanalisis && !usaProveedorExterno"
          message="Offline preparation stores this PDF, template, settings, and pending results in this browser on this device until the result is sent. Use only a trusted, private device."
          tone="warning"
        />

        <InlineNotice
          v-if="error !== null"
          :message="error"
          :tone="tonoError"
        />

        <InlineNotice
          v-if="messageExito !== null"
          :message="messageExito"
          tone="success"
        />

        <dl class="grid gap-2 border border-border bg-surface-2 p-3 text-sm sm:grid-cols-3">
          <div>
            <dt class="text-text-3">
              Template
            </dt>
            <dd class="break-all text-text">
              {{ textoTemplateSeleccionada }}
            </dd>
          </div>
          <div>
            <dt class="text-text-3">
              Model
            </dt>
            <dd class="text-text">
              {{ modeloEnCatalogo?.name ?? configuracion?.modelo ?? 'Not configured' }}
            </dd>
          </div>
          <div>
            <dt class="text-text-3">
              Chunk size
            </dt>
            <dd class="text-text">
              {{ pagesPerChunkDelModelo }} pages per chunk
            </dd>
          </div>
        </dl>

        <SelectField
          v-if="!esReanalisis"
          id="plantilla-analisis"
          v-model="plantillaSeleccionadaId"
          label="Template for this analysis"
          :options="opcionesTemplate"
          :disabled="fase !== 'listo' || opcionesTemplate.length === 0 || paqueteOfflineGuardado"
          help="Only active versions are shown. The selection applies to this analysis and does not change other templates."
          @update:model-value="seleccionarTemplate"
        />

        <div class="flex flex-wrap items-center gap-2">
          <StatusBadge
            v-if="usaProveedorExterno"
            text="Cloud modelo · no download required"
            tone="neutro"
          />
          <StatusBadge
            v-else-if="modeloListo === true"
            text="Model available on this device"
            tone="success"
          />
          <StatusBadge
            v-else-if="modeloListo === false"
            text="Model not downloaded"
            tone="warning"
          />

          <Button
            v-if="!esReanalisis && !usaProveedorExterno && enLinea && !paqueteOfflineGuardado"
            id="preparar-analisis-offline"
            variante="secundario"
            :disabled="fase !== 'listo' || plantilla === null || modeloListo !== true"
            @click="prepararParaUsoSinConexion"
          >
            Prepare for offline use
          </Button>

          <StatusBadge
            v-else-if="paqueteOfflineGuardado"
            text="Prepared for offline analysis"
            tone="success"
          />

          <Button
            :id="esReanalisis ? 'reanalizar-documento' : 'analizar-documento'"
            variante="primary"
            :disabled="!puedeAnalizar"
            @click="analizar"
          >
            {{ textoDelButton }}
          </Button>

          <Button
            v-if="modeloListo === false"
            id="descargar-modelo"
            variante="secundario"
            @click="dialogoModelo = true"
          >
            Download modelo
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
              v-for="(evento, indice) in eventosConsola"
              :key="`${indice}-${evento}`"
            >
              {{ evento }}
            </li>
          </ol>
          <p
            v-if="statusInferencia !== null"
            class="mt-2 text-xs text-text-2"
            role="status"
          >
            {{ statusInferencia }}
          </p>
        </div>
      </div>
    </Panel>

    <Panel
      v-if="progreso !== null || trabajoId !== null"
      title="Progress"
    >
      <p
        class="mb-2 text-sm text-text-2"
        role="status"
      >
        Status: {{ statusTrabajoVisible }} · Elapsed time: {{ tiempoTranscurrido }}
      </p>
      <ProgressBar
        :percentage="porcentaje"
        label="Analysis progress"
      />
      <p
        class="mt-2 text-sm text-text-2"
        role="status"
      >
        {{ descripcionProgreso }}
      </p>
      <ol
        v-if="actividadesTrabajo.length > 0"
        class="mt-3 space-y-1 border-t border-border pt-3 text-xs text-text-3"
        aria-label="Job activity"
      >
        <li
          v-for="actividad in actividadesTrabajo"
          :key="actividad.id_reporte"
        >
          {{ actividad.message }}<span v-if="actividad.pagina_inicio !== null"> · pages {{ actividad.pagina_inicio }}-{{ actividad.pagina_fin }}</span>
        </li>
      </ol>
      <p
        v-if="totalDeBloques > 0"
        class="mt-1 text-xs text-text-3"
      >
        Analysis requires {{ totalDeBloques }} inference requests.
      </p>
    </Panel>

    <Panel
      v-if="resultado !== null"
      title="Result"
    >
      <h2 class="text-base font-semibold text-text">
        Executive summary
      </h2>
      <p class="mt-1 text-sm text-text-2">
        {{ resultado.resumenEjecutivo }}
      </p>

      <h2 class="mt-4 text-base font-semibold text-text">
        Vulnerabilities
      </h2>

      <EmptyState
        v-if="resultado.risks.length === 0"
        title="No vulnerabilities found"
        text="The modelo found no vulnerabilities in this document. This does not mean that none exist."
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
            v-for="riesgo in resultado.risks"
            :key="riesgo.clave"
            class="border-b border-border"
          >
            <td class="px-2 py-1.5 align-top">
              <p class="font-medium text-text">
                {{ riesgo.titulo }}
              </p>
              <p class="text-text-2">
                {{ riesgo.descripcion }}
              </p>
            </td>
            <td class="px-2 py-1.5 align-top">
              <StatusBadge
                :text="confidenceLabel(riesgo.confidence)"
                :tone="confidenceTone(riesgo.confidence)"
              />
            </td>
            <td class="px-2 py-1.5 align-top text-text-2">
              Pages {{ riesgo.evidencia.paginas.join(', ') }}
            </td>
          </tr>
        </tbody>
      </table>

      <div
        v-if="envioPendiente"
        class="mt-4 flex flex-wrap items-center gap-2"
      >
        <Button
          id="retry-result"
          variante="secundario"
          @click="reenviarElResultado"
        >
          Retry sending
        </Button>
      </div>
    </Panel>

    <Panel
      v-if="comparacion !== null"
      title="Comparison with previous analysis"
    >
      <dl class="grid gap-2 border border-border bg-surface-2 p-3 text-sm sm:grid-cols-3">
        <div>
          <dt class="text-text-3">
            Fields detected before
          </dt>
          <dd class="text-text">
            {{ comparacion?.fields_detectados_anterior ?? 0 }}
          </dd>
        </div>
        <div>
          <dt class="text-text-3">
            Fields detected now
          </dt>
          <dd class="text-text">
            {{ comparacion?.fields_detectados_actual ?? 0 }}
          </dd>
        </div>
        <div>
          <dt class="text-text-3">
            Fields lost
          </dt>
          <dd class="text-text">
            {{ comparacion?.fields_perdidos ?? 0 }}
          </dd>
        </div>
      </dl>

      <InlineNotice
        v-if="avisoDeComparacion !== ''"
        class="mt-3"
        :message="avisoDeComparacion"
        tone="warning"
      />

      <InlineNotice
        v-if="advertenciaDeComparacion !== ''"
        class="mt-3"
        :message="advertenciaDeComparacion"
        tone="warning"
      />

      <div class="mt-4 grid gap-4 sm:grid-cols-3">
        <div
          v-for="grupo in gruposDeComparacion"
          :key="grupo.titulo"
        >
          <h3 class="text-sm font-semibold text-text-2">
            {{ grupo.titulo }}
          </h3>
          <ul
            v-if="grupo.risks.length > 0"
            class="mt-2 space-y-1 text-sm text-text-2"
          >
            <li
              v-for="riesgo in grupo.risks"
              :key="riesgo.clave"
            >
              <span class="font-mono text-xs text-text-3">
                {{ riesgo.clave }}
              </span>
              <span class="text-text">{{ riesgo.titulo }}</span>
              <span
                v-if="riesgo.datos_cambiaron"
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
      :open="dialogoModelo"
      :nombre-modelo="modeloEnCatalogo?.name ?? configuracion?.modelo ?? ''"
      :bytes-totales="bytesDelModelo"
      :downloading="statusDelModelo?.status === 'descargando'"
      :progress="
        statusDelModelo === null
          ? null
          : {porcentaje: statusDelModelo.porcentaje,
            bytesDescargados: statusDelModelo.bytesDescargados,
            bytesTotales: statusDelModelo.bytesTotales,
            segundosRestantes: statusDelModelo.segundosRestantes,
          }
      "
      :error="statusDelModelo?.error?.message ?? null"
      @close="dialogoModelo = false"
      @descargar="descargarElModelo"
      @reintentar="descargarElModelo"
    />
  </div>
</template>
