<script setup lang="ts">
/**
 * Detalle de un documento (HU-09).
 *
 * La pantalla es `/documentos/:id`. Muestra el documento con su status, su
 * resultado (el resumen ejecutivo, los risks y los resumenes por bloque) y
 * el boton de descarga.
 *
 * **El analisis puede no existir todavia** (CA-11): un documento en proceso o
 * en error responde 404 en el endpoint de analisis. La pantalla entonces
 * muestra el status del documento y su avance: **nunca un analisis vacio**.
 *
 * **La descarga va por URL firmada** (CA-07): el backend genera una URL de
 * una hora y el navegador abre esa URL. Si el storage responde 400 o
 * 403, el enlace expiro y la pantalla pide uno nuevo (SP-10).
 *
 * **La path del bucket no se pide ni se muestra** (CA-14): el DTO no la
 * trae y esta pantalla tampoco la busca.
 *
 * Lo que si es de HU-07 es la **entrada al analisis**: el boton lleva a la
 * pantalla que dispara el pipeline en el navegador. Y lo que es de HU-10 es la
 * **reanalyze entry point**: the action is offered **only** when the template
 * cambio desde el analisis anterior y la persona tiene el permiso de analizar
 * (CA-04). Sin las dos condiciones, la accion no aparece.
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
import { confidenceLabel } from '@/shared/confidence'
import { evaluateReanalysis, type EstadoReanalisis } from '@/services/reanalysis'
import { usePermissionsStore } from '@/stores/permissions'

/**
 * El documento: lo que el detail muestra del archivo y de su status.
 *
 * El DTO del backend no expone la path del bucket (CA-14), y esta pantalla
 * no la busca.
 */
type Documento = {
  documento_id: string
  nombre_archivo: string
  total_paginas: number
  status: string
  error_message?: string | null
  tiene_archivo: boolean
  creado_en?: string | null
  trabajo?: Trabajo | null
}

/** El ultimo trabajo del documento: su avance (CA-10). */
type Trabajo = {
  status: string
  progreso: number
  paso_actual?: string | null
  duracion_ms?: number | null
}

/**
 * Un riesgo del analisis, con los fields que la pantalla muestra.
 *
 * El backend los manda como `list[dict]`: la forma la fija el pipeline
 * (`docs/ANALYSIS-RESULT-CONTRACT.md`), no el DTO de la API. Por eso los
 * fields se leen con una comprobacion: lo que no llega con la forma
 * esperada no se muestra, y la pantalla no se rompe.
 */
type Riesgo = {
  clave: string
  titulo: string
  descripcion: string
  datos: Record<string, unknown>
  evidencia: { paginas: number[]; cita: string }
  confidence: string
}

/** El resumen de un bloque (HU-09, seccion 6). */
type ResumenBloque = {
  indice: number
  paginas: string
  resumen: string
}

/** El analisis completo (HU-09, seccion 6). */
type Analisis = {
  documento_id: string
  total_bloques: number
  resumen_ejecutivo?: string | null
  risks: Riesgo[]
  resumenes: ResumenBloque[]
  plantilla_version?: number | null
}

type Bloque = {
  indice: number
  paginas: string
  resumen: string
  datos: Record<string, unknown>[]
}

const route = useRoute()
const router = useRouter()
const permissions = usePermissionsStore()

/** El documento que se muestra. */
const documento = ref<Documento | null>(null)
/** La pantalla esta pidiendo el documento. */
const cargando = ref(true)
/** El message de la API, si la consulta del documento fallo. */
const error = ref<string | null>(null)

/** El analisis del documento, si ya existe. */
const analisis = ref<Analisis | null>(null)
/** La pantalla esta pidiendo el analisis. */
const cargandoAnalisis = ref(true)
/** El message de la API, si la consulta del analisis fallo. */
const errorAnalisis = ref<string | null>(null)
/** El analisis no existe todavia: 404, no un analisis vacio (CA-11). */
const analisisAusente = ref(false)
/** La pagina de bloques actualmente visible. */
const bloques = ref<Bloque[]>([])
const cargandoBloques = ref(false)
const errorBloques = ref<string | null>(null)
const paginaBloques = ref(1)
const totalBloques = ref(0)
const tamanoPaginaBloques = 20

/**
 * El avance del trabajo, si el documento esta en proceso (CA-10).
 *
 * Lo trae el detail: el ultimo trabajo del documento.
 */
const avance = computed<Trabajo | null>(() => documento.value?.trabajo ?? null)

/** Se esta generando el enlace de descarga. */
const descargando = ref(false)
/** El message de la API, si la descarga fallo. */
const errorDescarga = ref<string | null>(null)
/** El aviso de la ultima descarga. */
const avisoDescarga = ref<string | null>(null)
const dialogoEliminarAbierto = ref(false)
const eliminando = ref(false)
const errorEliminar = ref<string | null>(null)

/** El documento que se muestra: lo dice la path. */
const documentoId = computed(() => {
  const valor = route.params['id']
  if (Array.isArray(valor)) return valor[0] ?? ''
  return valor ?? ''
})

/**
 * Reanalysis status.
 *
 * Es una consulta de solo lectura: la API dice si el documento se puede
 * reanalizar y por que no. La accion se ofrece con esa response (CA-04),
 * sin depender de la consulta de resultados.
 */
const statusReanalisis = ref<EstadoReanalisis | null>(null)

/** Consulta si el documento se puede reanalizar con la plantilla vigente. */
async function consultarElEstadoDeReanalisis(): Promise<void> {
  try {
    const response = await apiClient.GET('/api/v1/documents/{document_id}/reanalyze', {
      params: { path: { document_id: documentoId.value } },
    })
    if (!response.response.ok) {
      throw errorFromResponse(response.error, response.response.status)
    }
    statusReanalisis.value = evaluateReanalysis(response.data?.data)
  } catch {
// If the status cannot be checked, do not offer the action: missing
// permissions are denied (AGENTS.md rule 2.2).
    statusReanalisis.value = { sePuede: false, message: null }
  }
}

onMounted(() => {
  void permissions.load()
  void cargar()
})

// This component can display another document: reload everything when the
// route ID changes.
watch(documentoId, () => {
  void cargar()
})

/** El texto de un fallo cualquiera, para la persona que lo lee. */
function messageDe(fallo: unknown, porDefecto: string): string {
  return fallo instanceof Error ? fallo.message : porDefecto
}

/** Carga el documento y su analisis. */
async function cargar(): Promise<void> {
  await cargarElDocumento()
  await cargarElAnalisis()
  await consultarElEstadoDeReanalisis()
}

/** Pide el documento. */
async function cargarElDocumento(): Promise<void> {
  cargando.value = true
  error.value = null
  try {
    const response = await apiClient.GET('/api/v1/documents/{document_id}', {
      params: { path: { document_id: documentoId.value } },
    })
    if (!response.response.ok) {
      throw errorFromResponse(response.error, response.response.status)
    }
    const datos = response.data?.data
    documento.value = datos ? {
      documento_id: datos.document_id,
      nombre_archivo: datos.file_name,
      total_paginas: datos.total_pages,
      status: datos.state,
      ...(datos.error_message === undefined ? {} : { error_message: datos.error_message }),
      tiene_archivo: datos.has_file,
      ...(datos.created_at === undefined ? {} : { creado_en: datos.created_at }),
      trabajo: datos.trabajo ? {
        status: datos.trabajo.state,
        progreso: datos.trabajo.progress,
        ...(datos.trabajo.current_step === undefined ? {} : { paso_actual: datos.trabajo.current_step }),
        ...(datos.trabajo.duration_ms === undefined ? {} : { duracion_ms: datos.trabajo.duration_ms }),
      } : null,
    } : null
  } catch (fallo) {
    documento.value = null
    error.value = messageDe(
      fallo,
      'Could not load the document. Check your connection and try again.',
    )
  } finally {
    cargando.value = false
  }
}

/**
 * Pide el analisis.
 *
 * Un 404 significa que el analisis todavia no existe (documento en proceso o
 * en error): no es un fallo de la pantalla y **no se inventa un analisis
 * vacio** (CA-11).
 */
async function cargarElAnalisis(): Promise<void> {
  cargandoAnalisis.value = true
  errorAnalisis.value = null
  analisisAusente.value = false
  paginaBloques.value = 1
  totalBloques.value = 0
  bloques.value = []
  errorBloques.value = null
  try {
    const response = await apiClient.GET('/api/v1/documents/{document_id}/analysis', {
      params: { path: { document_id: documentoId.value } },
    })
    if (response.response.status === 404) {
      analisis.value = null
      analisisAusente.value = true
      return
    }
    if (!response.response.ok) {
      throw errorFromResponse(response.error, response.response.status)
    }
    const datos = response.data?.data
    if (datos === null || datos === undefined) {
      analisis.value = null
      return
    }
    const riesgos = datos.risks ?? []
    analisis.value = {
      documento_id: datos.document_id,
      total_bloques: datos.total_chunks,
      ...(datos.executive_summary === undefined ? {} : { resumen_ejecutivo: datos.executive_summary }),
      ...(datos.template_version === undefined ? {} : { plantilla_version: datos.template_version }),
      risks: riesgos.flatMap((riesgo) => {
        const normalizado = normalizarRiesgo(riesgo)
        return normalizado === null ? [] : [normalizado]
      }),
      resumenes: (datos.summaries ?? []).map((summary) => ({
        indice: summary.index,
        paginas: summary.pages,
        resumen: summary.summary,
      })),
    }
    await cargarBloques()
  } catch (fallo) {
    analisis.value = null
    errorAnalisis.value = messageDe(
      fallo,
      'Could not load the analysis. Check your connection and try again.',
    )
  } finally {
    cargandoAnalisis.value = false
  }
}

/** Convierte un riesgo del JSONB a la forma que consume la pantalla. */
function normalizarRiesgo(valor: unknown): Riesgo | null {
  if (typeof valor !== 'object' || valor === null || Array.isArray(valor)) return null
  const riesgo = valor as Record<string, unknown>
  const evidencia = riesgo['evidence'] ?? riesgo['evidencia']
  if (typeof evidencia !== 'object' || evidencia === null || Array.isArray(evidencia)) return null
  const evidenciaObjeto = evidencia as Record<string, unknown>
  const paginas = evidenciaObjeto['pages'] ?? evidenciaObjeto['paginas']
  const confidence = riesgo['confidence'] ?? riesgo['confianza']
  const key = riesgo['key'] ?? riesgo['clave']
  const titulo = riesgo['title'] ?? riesgo['titulo']
  const descripcion = riesgo['description'] ?? riesgo['descripcion']
  if (
    typeof key !== 'string' ||
    typeof titulo !== 'string' ||
    typeof descripcion !== 'string' ||
    (typeof confidence !== 'string' && confidence !== null) ||
    !Array.isArray(paginas) ||
    !paginas.every((pagina) => typeof pagina === 'number')
  ) {
    return null
  }
  const datos = riesgo['datos']
  return {
    clave: key,
    titulo,
    descripcion,
    datos: typeof datos === 'object' && datos !== null && !Array.isArray(datos)
      ? datos as Record<string, unknown>
      : {},
    evidencia: {
      paginas: paginas as number[],
      cita: typeof evidenciaObjeto['quote'] === 'string' ? evidenciaObjeto['quote'] :
        typeof evidenciaObjeto['cita'] === 'string' ? evidenciaObjeto['cita'] : '',
    },
    confidence: typeof confidence === 'string' ? confidence : '',
  }
}

/** Pide una pagina de bloques con los datos que originaron cada riesgo. */
async function cargarBloques(): Promise<void> {
  cargandoBloques.value = true
  errorBloques.value = null
  try {
    const response = await apiClient.GET('/api/v1/documents/{document_id}/chunks', {
      params: {
        path: { document_id: documentoId.value },
        query: { page: paginaBloques.value, size: tamanoPaginaBloques },
      },
    })
    if (!response.response.ok) {
      throw errorFromResponse(response.error, response.response.status)
    }
    const pagina = response.data
    bloques.value = (pagina?.data?.chunks ?? []).map((bloque) => ({
      indice: bloque.index,
      paginas: bloque.pages,
      resumen: bloque.summary,
      datos: bloque.data ?? [],
    }))
    totalBloques.value = pagina?.total ?? 0
  } catch (fallo) {
    bloques.value = []
    errorBloques.value = messageDe(
      fallo,
      'Could not load the analysis blocks.',
    )
  } finally {
    cargandoBloques.value = false
  }
}

function cambiarPaginaBloques(delta: number): void {
  paginaBloques.value = Math.max(1, paginaBloques.value + delta)
  void cargarBloques()
}

const totalPaginasBloques = computed(() =>
  totalBloques.value === 0 ? 0 : Math.ceil(totalBloques.value / tamanoPaginaBloques),
)

/**
 * Pide el enlace de descarga.
 *
 * La URL firmada dura una hora (CA-07). El PDF no pasa por el backend: lo
 * baja el navegador directamente del storage privado.
 */
async function pedirElEnlace(): Promise<{ url: string; caduca: number } | null> {
  const response = await apiClient.GET('/api/v1/documents/{document_id}/download', {
    params: { path: { document_id: documentoId.value } },
  })
  if (!response.response.ok) {
    throw errorFromResponse(response.error, response.response.status)
  }
  const datos = response.data?.data
  if (datos === null || datos === undefined) {
    return null
  }
  return { url: datos.signed_url, caduca: datos.expires_in }
}

/** Abre el enlace en una pestana nueva. */
function abrirElEnlace(url: string): void {
  window.open(url, '_blank', 'noopener')
}

/** Abre el PDF en el visor del navegador, quitando el modo de descarga forzada. */
function abrirVistaPrevia(url: string): void {
  const urlVistaPrevia = new URL(url)
  urlVistaPrevia.searchParams.delete('download')
  window.open(urlVistaPrevia.toString(), '_blank', 'noopener')
}

/** Abre una vista previa temporal sin iniciar la descarga local del PDF. */
async function previsualizar(): Promise<void> {
  descargando.value = true
  errorDescarga.value = null
  avisoDescarga.value = null
  try {
    const enlace = await pedirElEnlace()
    if (enlace === null) {
      errorDescarga.value = 'Could not create a preview link for this document.'
      return
    }
    abrirVistaPrevia(enlace.url)
  } catch (fallo) {
    errorDescarga.value = messageDe(
      fallo,
      'Could not open the preview. Check your connection and try again.',
    )
  } finally {
    descargando.value = false
  }
}

/**
 * Descarga el archivo original.
 *
 * Si el storage responde 400 o 403, el enlace expiro (SP-10): se
 * pide uno nuevo y se abre ese.
 */
async function descargar(): Promise<void> {
  descargando.value = true
  errorDescarga.value = null
  avisoDescarga.value = null
  try {
    const enlace = await pedirElEnlace()
    if (enlace === null) {
      errorDescarga.value = 'Could not create a download link.'
      return
    }
    abrirElEnlace(enlace.url)
  } catch (fallo) {
    const status = fallo instanceof ApiError ? fallo.status : 0
    if (status === 400 || status === 403) {
      try {
        const nuevo = await pedirElEnlace()
        if (nuevo !== null) {
          abrirElEnlace(nuevo.url)
          avisoDescarga.value = 'The previous link expired; a new one has been generated.'
          return
        }
      } catch (segundoFallo) {
        errorDescarga.value = messageDe(
          segundoFallo,
          'Could not create a download link. Check your connection and try again.',
        )
        return
      }
    }
    errorDescarga.value = messageDe(
      fallo,
      'Could not create a download link. Check your connection and try again.',
    )
  } finally {
    descargando.value = false
  }
}

/** Lanza el analisis del documento (HU-07). */
function analizar(): void {
  void router.push({ name: 'document-analysis', params: { id: documentoId.value } })
}

/** Start reanalysis with the current template (HU-10). */
function reanalizar(): void {
  void router.push({ name: 'document-reanalysis', params: { id: documentoId.value } })
}

/** Encola el documento para el analisis local (HU-08). */
function encolarAnalisis(): void {
  const cola = enqueueDocument(documentoId.value)
  if (cola[0] === documentoId.value) analizar()
}

/** Abre la confirmacion explicita del borrado irreversible (HU-12, CA-09). */
function pedirConfirmacionDeBorrado(): void {
  errorEliminar.value = null
  dialogoEliminarAbierto.value = true
}

/** Elimina el documento y su archivo; al terminar vuelve al listdo. */
async function eliminarDocumento(): Promise<void> {
  eliminando.value = true
  errorEliminar.value = null
  try {
    const response = await apiClient.DELETE('/api/v1/documents/{document_id}', {
      params: { path: { document_id: documentoId.value } },
    })
    if (!response.response.ok) {
      throw errorFromResponse(response.error, response.response.status)
    }
    dialogoEliminarAbierto.value = false
    await router.push({ name: 'documents' })
  } catch (fallo) {
    errorEliminar.value = messageDe(
      fallo,
      'Could not delete the document. The file and record have not changed.',
    )
  } finally {
    eliminando.value = false
  }
}

/** El texto que dice el status de un documento. */
function textoDelEstado(status: string): string {
  switch (status) {
    case 'en_proceso':
      return 'In progress'
    case 'completado':
      return 'Completed'
    case 'error':
      return 'Error'
    case 'interrumpido':
      return 'Interrupted'
    case 'en_cola':
      return 'Queued'
    default:
      return status
  }
}

/** El color de la insignia del status. */
function tonoDelEstado(
  status: string,
): 'success' | 'warning' | 'error' | 'info' | 'neutro' {
  switch (status) {
    case 'completado':
      return 'success'
    case 'error':
      return 'error'
    case 'interrumpido':
    case 'en_cola':
      return 'warning'
    case 'en_proceso':
      return 'info'
    default:
      return 'neutro'
  }
}

/** Returns the badge tone for a risk's confidence level. */
function confidenceTone(confidence: string): 'success' | 'warning' | 'neutro' {
  if (confidence === 'high' || confidence === 'alta') return 'success'
  if (confidence === 'medium' || confidence === 'media') return 'warning'
  return 'neutro'
}

/** La fecha de un dato con marca de tiempo. */
function fechaDe(iso: string | null): string {
  if (iso === null || iso === '') return '—'
  const fecha = new Date(iso)
  if (Number.isNaN(fecha.getTime())) return '—'
  return fecha.toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' })
}

/** El tiempo que lleva el trabajo en marcha. */
function duracionDe(milisegundos: number | null): string {
  if (milisegundos === null) return '—'
  const segundos = Math.floor(milisegundos / 1000)
  const minutos = String(Math.floor(segundos / 60)).padStart(2, '0')
  const resto = String(segundos % 60).padStart(2, '0')
  return `${minutos}:${resto}`
}

/** Se puede analizar: hay permiso y el documento no esta completado. */
const puedeAnalizar = computed(
  () =>
    permissions.has('documents.analyze') &&
    documento.value !== null &&
    documento.value.tiene_archivo &&
    documento.value.status !== 'completado',
)

/** Se puede descargar: el permiso lo exige (CA-08). */
const puedeDescargar = computed(() => permissions.has('files.download'))

/** El permiso se vuelve a validar en el caso de uso; aqui solo oculta la accion. */
const puedeEliminar = computed(
  () => documento.value !== null && permissions.has('documents.delete'),
)

/**
 * Se puede reanalizar: la API lo dice y la persona tiene el permiso (CA-04).
 *
 * Son las dos condiciones: sin permiso la accion no se ofrece, y si la
 * plantilla no cambio desde el analisis anterior tampoco hay nada que
 * reanalizar.
 */
const puedeReanalizar = computed(
  () => statusReanalisis.value?.sePuede === true && permissions.has('documents.analyze') && documento.value?.tiene_archivo === true,
)

/**
 * El message de la pantalla sin analisis.
 *
 * Depende del status del documento: un documento en proceso va a tener
 * analisis, y uno en error no lo va a tener nunca.
 */
const messageSinAnalisis = computed(() => {
  const status = documento.value?.status
  if (status === 'en_proceso') {
    return 'Analysis is in progress. The executive summary and findings will appear here when it is complete.'
  }
  if (status === 'error') {
    return 'The document analysis failed. There are no results to display.'
  }
  return 'There is no analysis for this document yet.'
})

/** El titulo de la seccion del resultado. */
const tituloDelResultado = computed(() =>
  analisisAusente.value ? 'No analysis yet' : 'Analysis results',
)
</script>

<template>
  <div class="space-y-6">
    <header class="flex flex-wrap items-start justify-between gap-4 border-b border-border pb-4">
      <div>
        <h1 class="text-xl font-semibold text-text">
          {{ documento?.nombre_archivo ?? 'Document' }}
        </h1>
        <p class="mt-1 text-sm text-text-3">
          Analysis status and results.
        </p>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <Button
          v-if="puedeDescargar"
          id="previsualizar-documento"
          variante="secundario"
          :disabled="descargando"
          @click="previsualizar"
        >
          {{ descargando ? 'Preparing...' : 'Preview' }}
        </Button>
        <Button
          v-if="puedeDescargar"
          id="descargar-documento"
          variante="secundario"
          :disabled="descargando"
          @click="descargar"
        >
          {{ descargando ? 'Preparing...' : 'Download original' }}
        </Button>
        <Button
          v-if="puedeAnalizar"
          id="analizar-desde-detail"
          variante="primary"
          @click="analizar"
        >
          Analyze document
        </Button>
        <Button
          v-if="puedeAnalizar"
          id="encolar-analisis"
          variante="secundario"
          @click="encolarAnalisis"
        >
          Queue analysis
        </Button>
        <Button
          v-if="puedeReanalizar"
          id="reanalizar-desde-detail"
          variante="secundario"
          @click="reanalizar"
        >
          Reanalyze with the current template
        </Button>
        <Button
          v-if="puedeEliminar"
          id="eliminar-documento"
          variante="peligro"
          @click="pedirConfirmacionDeBorrado"
        >
          Delete document
        </Button>
      </div>
    </header>

    <InlineNotice
      v-if="documento !== null && !documento.tiene_archivo"
      tone="warning"
      message="This report is registered, but its PDF is not archived. Return to Documents and choose Retry PDF upload before analyzing it."
    />

    <InlineNotice
      v-if="errorEliminar !== null"
      class="mt-6"
      :message="errorEliminar"
    />

    <Dialog
      :open="dialogoEliminarAbierto"
      title="Delete document"
      @close="dialogoEliminarAbierto = false"
    >
      <p class="text-sm text-text-2">
        This document and its original file will be permanently deleted from storage.
        This action cannot be undone.
      </p>
      <template #acciones>
        <Button
          variante="secundario"
          :disabled="eliminando"
          @click="dialogoEliminarAbierto = false"
        >
          Cancel
        </Button>
        <Button
          id="confirmar-eliminar-documento"
          variante="peligro"
          :disabled="eliminando"
          @click="eliminarDocumento"
        >
          {{ eliminando ? 'Deleting...' : 'Delete permanently' }}
        </Button>
      </template>
    </Dialog>

    <InlineNotice
      v-if="error !== null"
      class="mt-6"
      :message="error"
    />

    <InlineNotice
      v-if="avisoDescarga !== null"
      class="mt-6"
      :message="avisoDescarga"
      tone="warning"
    />

    <InlineNotice
      v-if="errorDescarga !== null"
      class="mt-6"
      :message="errorDescarga"
    />

    <Loading
      v-if="cargando"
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
                :text="textoDelEstado(documento?.status ?? '')"
                :tone="tonoDelEstado(documento?.status ?? '')"
              />
            </dd>
          </div>
          <div>
            <dt class="text-xs uppercase tracking-wide text-text-3">
              Pages
            </dt>
            <dd class="mt-1 text-sm text-text-2">
              {{ documento?.total_paginas ?? '—' }}
            </dd>
          </div>
          <div>
            <dt class="text-xs uppercase tracking-wide text-text-3">
              Uploaded
            </dt>
            <dd class="mt-1 text-sm text-text-2">
              {{ fechaDe(documento?.creado_en ?? null) }}
            </dd>
          </div>
        </dl>

        <InlineNotice
          v-if="documento?.status === 'error' && documento.error_message != null"
          class="mt-3"
          :message="documento.error_message"
        />
      </Panel>

      <!--
        El avance de un documento que esta en proceso (CA-10). El progreso
        vive en el trabajo, no en el documento.
      -->
      <Panel
        v-if="avance !== null"
        title="Progress"
      >
        <ProgressBar
          :percentage="avance.progreso"
          label="Analysis progress"
        />
        <p
          class="mt-2 text-sm text-text-2"
          role="status"
        >
          {{ avance.paso_actual ?? 'Waiting for the next step' }}
        </p>
        <p class="mt-1 text-xs text-text-3">
          {{ textoDelEstado(avance.status) }} · Duration: {{ duracionDe(avance.duracion_ms ?? null) }}
        </p>
      </Panel>

      <Panel :title="tituloDelResultado">
        <Loading v-if="cargandoAnalisis" />

        <InlineNotice
          v-else-if="errorAnalisis !== null"
          :message="errorAnalisis"
        />

        <!--
          El analisis todavia no existe (CA-11): se dice, pero no se inventa
          un analisis vacio.
        -->
        <EmptyState
          v-else-if="analisis === null"
          :title="tituloDelResultado"
          :text="messageSinAnalisis"
        />

        <template v-else>
          <h2 class="text-base font-semibold text-text">
            Executive summary
          </h2>
          <p class="mt-1 text-sm text-text-2">
            {{ analisis.resumen_ejecutivo ?? 'No executive summary' }}
          </p>

          <h2 class="mt-4 text-base font-semibold text-text">
            Vulnerabilities
          </h2>

          <EmptyState
            v-if="analisis.risks.length === 0"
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
                v-for="riesgo in analisis.risks"
                :key="riesgo.clave"
                class="border-b border-border"
              >
                <td class="px-2 py-1.5 align-top">
                  <p class="font-semibold text-text-2">
                    {{ riesgo.titulo }}
                  </p>
                  <p class="text-text-2">
                    {{ riesgo.descripcion }}
                  </p>
                  <pre
                    v-if="Object.keys(riesgo.datos).length > 0"
                    class="mt-1 whitespace-pre-wrap font-mono text-xs text-text-3"
                  >{{ JSON.stringify(riesgo.datos, null, 2) }}</pre>
                </td>
                <td class="px-2 py-1.5 align-top">
                  <StatusBadge
                    v-if="riesgo.confidence !== ''"
                    :text="confidenceLabel(riesgo.confidence)"
                    :tone="confidenceTone(riesgo.confidence)"
                  />
                </td>
                <td class="px-2 py-1.5 align-top text-text-2">
                  Pages {{ riesgo.evidencia.paginas.join(', ') }}
                  <p
                    v-if="riesgo.evidencia.cita !== ''"
                    class="mt-1 text-xs text-text-3"
                  >
                    {{ riesgo.evidencia.cita }}
                  </p>
                </td>
              </tr>
            </tbody>
          </table>

          <h2 class="mt-4 text-base font-semibold text-text">
            Block details
          </h2>

          <EmptyState
            v-if="!cargandoBloques && errorBloques === null && bloques.length === 0"
            title="Analysis has no blocks"
            text="There is no source data to display for this document."
          />

          <Loading v-else-if="cargandoBloques" />
          <InlineNotice
            v-else-if="errorBloques !== null"
            :message="errorBloques"
          />

          <div
            v-else-if="bloques.length > 0"
            class="mt-2 max-h-96 overflow-y-auto"
          >
            <table class="w-full border-collapse text-sm">
              <caption class="sr-only">
                Structured data and summary for each block, with its page range
              </caption>
              <thead>
                <tr>
                  <th
                    scope="col"
                    class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
                  >
                    <span class="text-xs uppercase tracking-wide text-text-3">
                      Block
                    </span>
                  </th>
                  <th
       
                    scope="col"
                    class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
                  >
                    <span class="text-xs uppercase tracking-wide text-text-3">
                      Pages
                    </span>
                  </th>
                  <th
                    scope="col"
                    class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
                  >
                    <span class="text-xs uppercase tracking-wide text-text-3">
                      Summary and extracted data
                    </span>
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="bloque in bloques"
                  :key="bloque.indice"
                  class="border-b border-border"
                >
                  <th
                    scope="row"
                    class="px-2 py-1.5 text-left font-normal font-mono text-xs text-text-2"
                  >
                    {{ bloque.indice }}
                  </th>
                  <td class="px-2 py-1.5 font-mono text-xs text-text-2">
                    {{ bloque.paginas }}
                  </td>
                  <td class="px-2 py-1.5 text-text-2">
                    <p>{{ bloque.resumen }}</p>
                    <pre
                      v-if="bloque.datos.length > 0"
                      class="mt-1 whitespace-pre-wrap font-mono text-xs"
                    >{{ JSON.stringify(bloque.datos, null, 2) }}</pre>
                  </td>
                </tr>
              </tbody>
            </table>
            <nav
              v-if="totalPaginasBloques > 1"
              class="mt-2 flex items-center justify-between"
              aria-label="Block pagination"
            >
              <Button
                id="pagina-bloques-anterior"
                variante="secundario"
                :disabled="paginaBloques <= 1"
                @click="cambiarPaginaBloques(-1)"
              >
                Previous
              </Button>
              <span class="text-xs text-text-3">Page {{ paginaBloques }} of {{ totalPaginasBloques }} · {{ totalBloques }} blocks</span>
              <Button
                id="pagina-bloques-siguiente"
                variante="secundario"
                :disabled="paginaBloques >= totalPaginasBloques"
                @click="cambiarPaginaBloques(1)"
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
