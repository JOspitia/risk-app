<script setup lang="ts">
/**
 * Listado de documentos (HU-09).
 *
 * La pantalla es `/documentos`. Muestra los documentos visibles con su
 * status y su fecha, pagina con los metadatos que devuelve la API y filtra
 * por ambito, status y plantilla.
 *
 * **El filtro vive en la URL** (CA-13): el ambito y el status se leen de la
 * query y se escriben al cambiar, para que el enlace de la vista se pueda
 * compartir. No hay un status suelto al lado de la URL: hay una sola fuente,
 * la URL.
 *
 * **El ambito lo decide el permiso** (SP-04): el selector solo ofrece
 * `organizacion` si la persona tiene `analyses.view_all`. Sin ese permiso,
 * la API responde con la list propia: menos resultados, no un error. La
 * pantalla no inventa un 403.
 *
 * **Los parametros fuera de rango se recortan, no se rechazan** (SP-05 a
 * SP-07): los recorta la API. Si la pagina esta mas alla del total, la
 * list sale vacia con los metadatos correctos, y eso no es un error.
 *
 * **La path del bucket no se pide ni se muestra** (CA-14): el DTO no la
 * trae y esta pantalla tampoco la busca.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { apiClient, errorFromResponse } from '@/api/client'
import InlineNotice from '@/components/InlineNotice.vue'
import Button from '@/components/Button.vue'
import SelectField from '@/components/SelectField.vue'
import Loading from '@/components/Loading.vue'
import EmptyState from '@/components/EmptyState.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import Panel from '@/components/Panel.vue'
import Dialog from '@/components/Dialog.vue'
import { listTemplateFilterOptions, type TemplateFilterOption } from '@/services/templates'
import { usePermissionsStore } from '@/stores/permissions'
import type { components } from '@/api/types'

/** El status por el que se puede filtrar. */
type EstadoFiltro = 'todos' | 'en_proceso' | 'completado' | 'error' | 'interrumpido'

/** El ambito por el que se puede filtrar. */
type AmbitoFiltro = 'mis_documentos' | 'organizacion'

/**
 * Un documento del listdo.
 *
 * Son los fields que la tabla muestra. El DTO del backend no expone la path
 * del bucket (CA-14), y esta pantalla no la busca.
 */
type Documento = {
  documento_id: string
  nombre_archivo: string
  total_paginas: number
  has_file: boolean
  status: string
  creado_en?: string | null
  servicio?: string | null
  version_servicio?: string | null
  nombre_evaluacion?: string | null
  owner_defecto_nombre?: string | null
  fecha_reporte?: string | null
  fecha_vencimiento?: string | null
}
type DocumentoApi = components['schemas']['DocumentoListadoResource']

function mapearDocumento(documento: DocumentoApi): Documento {
  const statusLocal: Record<string, string> = {
    queued: 'en_cola',
    in_progress: 'en_proceso',
    completed: 'completado',
    error: 'error',
    interrupted: 'interrumpido',
  }
  return {
    documento_id: documento.document_id,
    nombre_archivo: documento.file_name,
    total_paginas: documento.total_pages,
    has_file: documento.has_file,
    status: statusLocal[documento.state] ?? documento.state,
    ...(documento.created_at !== undefined ? { creado_en: documento.created_at } : {}),
    ...(documento.service !== undefined ? { servicio: documento.service } : {}),
    ...(documento.service_version !== undefined ? { version_servicio: documento.service_version } : {}),
    ...(documento.evaluation_name !== undefined ? { nombre_evaluacion: documento.evaluation_name } : {}),
    ...(documento.default_owner_name !== undefined ? { owner_defecto_nombre: documento.default_owner_name } : {}),
    ...(documento.report_date !== undefined ? { fecha_reporte: documento.report_date } : {}),
    ...(documento.due_date !== undefined ? { fecha_vencimiento: documento.due_date } : {}),
  }
}

type GrupoServicio = { servicio: string; versiones: { version: string; documentos: Documento[] }[] }

/** Los statuss por los que se filtra, con su texto. */
const ESTADOS: { value: EstadoFiltro; text: string }[] = [
  { value: 'todos', text: 'All' },
  { value: 'en_proceso', text: 'In progress' },
  { value: 'completado', text: 'Completed' },
  { value: 'error', text: 'Error' },
  { value: 'interrumpido', text: 'Interrupted' },
]

/** Los ambitos por los que se filtra, con su texto. */
const AMBITOS: { value: AmbitoFiltro; text: string }[] = [
  { value: 'mis_documentos', text: 'My documents' },
  { value: 'organizacion', text: 'Organization' },
]

/** El tamano de pagina por defecto (HU-09, seccion 4). */
const TAMANO_POR_DEFECTO = 20
/** El tamano maximo que acepta la API. */
const TAMANO_MAXIMO = 100
const UUID_VALIDO = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

const route = useRoute()
const router = useRouter()
const permissions = usePermissionsStore()

/** Los documentos de la pagina que se esta viendo. */
const documentos = ref<Documento[]>([])
/** La pantalla esta pidiendo el listdo. */
const cargando = ref(true)
/** El message de la API, si la consulta fallo. Vive en la pantalla. */
const error = ref<string | null>(null)

/** El filtro por status. Lo que devuelve el selector. */
const filtroEstado = ref('todos')
/** El filtro por ambito. Lo que devuelve el selector. */
const filtroAmbito = ref('mis_documentos')
/** El filtro por plantilla: su identificador. */
const filtroTemplate = ref('')
/** Versiones disponibles: se resuelven desde analisis vigentes e historicos. */
const opcionesFiltroTemplates = ref<TemplateFilterOption[]>([])
const cargandoOpcionesTemplate = ref(true)
const errorOpcionesTemplate = ref<string | null>(null)
/** La pagina que se esta viendo. */
const pagina = ref(1)
/** El tamano de pagina. */
const tamano = ref(TAMANO_POR_DEFECTO)
/** El total de documentos visibles. */
const total = ref(0)
/** Cuantas paginas hay. */
const totalPaginas = ref(0)
/** Hay una pagina siguiente. */
const haySiguiente = ref(false)
/** Hay una pagina anterior. */
const hayAnterior = ref(false)
const pdfPreviewUrl = ref('')
const pdfPreviewTitle = ref('')
const pdfPreviewOpen = ref(false)
const documentosAgrupados = computed<GrupoServicio[]>(() => {
  const servicios = new Map<string, Map<string, Documento[]>>()
  for (const documento of documentos.value) {
    const servicio = documento.servicio || 'Service not specified'
    const version = documento.version_servicio || 'Version not specified'
    const versiones = servicios.get(servicio) ?? new Map<string, Documento[]>()
    const reportes = versiones.get(version) ?? []
    reportes.push(documento)
    versiones.set(version, reportes)
    servicios.set(servicio, versiones)
  }
  return [...servicios.entries()].map(([servicio, versiones]) => ({
    servicio,
    versiones: [...versiones.entries()].map(([version, reportes]) => ({ version, documentos: reportes })),
  }))
})

onMounted(() => {
  // Los permissions son de la session y se consultan una vez. Sin esto, quien
  // entra directo a esta pantalla tendria la list vacia y el boton de
  // carga no se mostraria nunca.
  void permissions.load()
  leerElFiltroDeLaUrl()
  void cargarDocumentos()
  void cargarOpcionesTemplate()
})

// El filtro vive en la URL: si la URL cambia, el listdo se vuelve a pedir.
// Asi funciona tambien el boton de atras del navegador y un enlace
// compartido con el filtro puesto.
watch(
  () => route.fullPath,
  () => {
    leerElFiltroDeLaUrl()
    void cargarDocumentos()
  },
)

/** El valor de un parametro de la query. La query siempre trae texto. */
function valorDeLaQuery(clave: string): string {
  const valor = route.query[clave]
  if (typeof valor === 'string') return valor
  if (Array.isArray(valor)) {
    const first = valor[0]
    return typeof first === 'string' ? first : ''
  }
  return ''
}

async function cargarOpcionesTemplate(): Promise<void> {
  cargandoOpcionesTemplate.value = true
  errorOpcionesTemplate.value = null
  try {
    opcionesFiltroTemplates.value = await listTemplateFilterOptions()
  } catch (fallo) {
    errorOpcionesTemplate.value =
      fallo instanceof Error ? fallo.message : 'Could not load templates.'
  } finally {
    cargandoOpcionesTemplate.value = false
  }
}

const opcionesDeTemplate = computed(() =>
  opcionesFiltroTemplates.value.map((opcion) => ({
    value: opcion.plantilla_id,
    text: `${opcion.nombre} · v${opcion.version} · ${opcion.analisis} analyses${opcion.isSystemTemplate ? ' · system' : ''}`,
  })),
)

const ayudaFiltroTemplate = computed(() => {
  if (errorOpcionesTemplate.value !== null) return errorOpcionesTemplate.value
  if (cargandoOpcionesTemplate.value) return 'Loading template versions...'
  if (opcionesDeTemplate.value.length === 0) {
    return 'No analyses are associated with a template version yet.'
  }
  return 'Filter by the version used for analysis, including history.'
})

/** El texto de un status es uno de los que acepta el filtro. */
function esEstado(valor: string): valor is EstadoFiltro {
  return ESTADOS.some((status) => status.value === valor)
}

/** El texto de un ambito es uno de los que acepta el filtro. */
function esAmbito(valor: string): valor is AmbitoFiltro {
  return AMBITOS.some((ambito) => ambito.value === valor)
}

/**
 * Lee el filtro de la URL.
 *
 * Lo que no esta en la URL es el valor por defecto: un enlace con un filtro
 * que no existe se abre con el filtro de siempre, no con un error.
 */
function leerElFiltroDeLaUrl(): void {
  const status = valorDeLaQuery('filtro_status')
  filtroEstado.value = esEstado(status) ? status : 'todos'

  const ambito = valorDeLaQuery('filtro_ambito')
  filtroAmbito.value = esAmbito(ambito) ? ambito : 'mis_documentos'

  const plantilla = valorDeLaQuery('filtro_plantilla')
  filtroTemplate.value = UUID_VALIDO.test(plantilla) ? plantilla : ''

  const paginaDeLaUrl = Number.parseInt(valorDeLaQuery('page'), 10)
  pagina.value = Number.isFinite(paginaDeLaUrl) && paginaDeLaUrl > 0 ? paginaDeLaUrl : 1

  const tamanoDeLaUrl = Number.parseInt(valorDeLaQuery('size'), 10)
  tamano.value =
    Number.isFinite(tamanoDeLaUrl) && tamanoDeLaUrl > 0
      ? Math.min(tamanoDeLaUrl, TAMANO_MAXIMO)
      : TAMANO_POR_DEFECTO
}

/** El status validado: el que se manda a la API. */
function statusParaLaApi(): EstadoFiltro {
  return esEstado(filtroEstado.value) ? filtroEstado.value : 'todos'
}

/** El ambito validado: el que se manda a la API. */
function ambitoParaLaApi(): AmbitoFiltro {
  return esAmbito(filtroAmbito.value) ? filtroAmbito.value : 'mis_documentos'
}

/**
 * Escribe el filtro en la URL.
 *
 * Con el filtro en la URL, el enlace de la vista se puede compartir: quien
 * lo abre ve la misma list (CA-13).
 */
async function escribirElFiltroEnLaUrl(): Promise<void> {
  const query: Record<string, string> = {
    filtro_status: statusParaLaApi(),
    filtro_ambito: ambitoParaLaApi(),
    page: String(pagina.value),
    size: String(tamano.value),
  }
  if (filtroTemplate.value !== '') {
    query['filtro_plantilla'] = filtroTemplate.value
  }
  await router.replace({ query })
}

/** Aplica el filtro: se escribe en la URL y el listdo se vuelve a pedir. */
async function aplicarElFiltro(): Promise<void> {
  pagina.value = 1
  await escribirElFiltroEnLaUrl()
}

/** Cambia de pagina. */
async function irAPagina(nuevaPagina: number): Promise<void> {
  if (nuevaPagina < 1) return
  pagina.value = nuevaPagina
  await escribirElFiltroEnLaUrl()
}

/**
 * Pide el listdo de documentos con el filtro y la pagina que se ven.
 *
 * Los parametros fuera de rango los recorta la API (SP-05 a SP-07): aqui no
 * se rechazan, se mandan tal cual.
 */
async function cargarDocumentos(): Promise<void> {
  cargando.value = true
  error.value = null
  try {
    const response = await apiClient.GET('/api/v1/documents', {
      params: {
        query: {
          page: pagina.value,
          size: tamano.value,
          status: statusParaLaApi(),
          scope: ambitoParaLaApi(),
          ...(filtroTemplate.value === ''
            ? {}
            : { template_id: filtroTemplate.value }),
        },
      },
    })
    if (!response.response.ok) {
      throw errorFromResponse(response.error, response.response.status)
    }

    // El envelope trae la pagina con sus documentos y, al lado, los
    // metadatos de la pagina (SKILL.md 8).
    const body = response.data
    documentos.value = (body?.data?.documents ?? []).map(mapearDocumento)
    total.value = body?.total ?? documentos.value.length
    tamano.value = body?.size ?? tamano.value
    pagina.value = body?.page ?? pagina.value
    totalPaginas.value = body?.totalPages ?? Math.ceil(total.value / tamano.value)
    haySiguiente.value = body?.hasNext ?? false
    hayAnterior.value = body?.hasPrevious ?? false
  } catch (fallo) {
    error.value =
      fallo instanceof Error
        ? fallo.message
        : 'Could not load documents. Check your connection and try again.'
  } finally {
    cargando.value = false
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

/** La fecha de carga del documento. */
function fechaDe(iso: string | null): string {
  if (iso === null || iso === '') return '—'
  const fecha = new Date(iso)
  if (Number.isNaN(fecha.getTime())) return '—'
  return fecha.toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' })
}

/** Se puede analizar: hay permiso para analizar. */
const puedeAnalizar = computed(() => permissions.has('documents.analyze'))

/**
 * El ambito que se ofrece.
 *
 * `organizacion` solo si la persona tiene `analyses.view_all`: sin ese
 * permiso la API responde con la list propia (SP-04).
 */
const opcionesDeAmbito = computed(() =>
  AMBITOS.filter(
    (ambito) => ambito.value === 'mis_documentos' || permissions.has('analyses.view_all'),
  ),
)

/** Los statuss que se ofrecen. */
const opcionesDeEstado = computed(() => ESTADOS)

/**
 * El texto no promete lo que la persona no puede hacer: sin el permiso de
 * analizar, la carga no existe para ella.
 */
const textoEmptyState = computed(() => {
  if (total.value > 0) {
    return 'There are no documents on this page. Return to the first page to view them.'
  }
  return puedeAnalizar.value
    ? 'Upload a PDF. It is validated in your browser and archived in your organization’s private storage. The document is registered as soon as it is uploaded.'
    : 'Uploading a document to this organization requires the documents.analyze permission.'
})

/** El titulo del status vacio: hay documentos o falta esta pagina. */
const tituloEmptyState = computed(() =>
  total.value > 0 ? 'No documents on this page' : 'No documents yet',
)

async function visualizarPdf(documentoId: string): Promise<void> {
  try {
    const response = await apiClient.GET('/api/v1/documents/{document_id}/download', {
      params: { path: { document_id: documentoId } },
    })
    if (!response.response.ok) throw errorFromResponse(response.error, response.response.status)
    const url = response.data?.data?.signed_url
    if (url) {
      const previewUrl = new URL(url)
      previewUrl.searchParams.delete('download')
      pdfPreviewUrl.value = previewUrl.toString()
      pdfPreviewTitle.value = documentos.value.find((documento) => documento.documento_id === documentoId)?.nombre_archivo
        ?? 'Report preview'
      pdfPreviewOpen.value = true
    }
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not open the report PDF.'
  }
}

function closePdfPreview(): void {
  pdfPreviewOpen.value = false
  pdfPreviewUrl.value = ''
}
</script>

<template>
  <div class="space-y-6">
    <header class="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-4">
      <div>
        <h1 class="text-xl font-semibold text-text">
          Services and pentests
        </h1>
        <p class="mt-1 text-sm text-text-3">
          History grouped by service, version, and report.
        </p>
      </div>
      <div class="flex flex-wrap items-center gap-3">
        <RouterLink
          v-if="puedeAnalizar"
          to="/documents/new"
          class="inline-flex h-8 items-center border border-transparent bg-primary px-3 text-sm font-medium text-white hover:bg-primary-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
        >
          + Upload report
        </RouterLink>
        <p v-else class="text-sm text-text-3">
          Analyzing documents requires the documents.analyze permission.
        </p>
      </div>
    </header>

    <!--
      Los filtros viven en la URL: por eso estan arriba de la tabla y no
      dentro de ella. Cambiar un filtro escribe en la query y el listdo se
      vuelve a pedir.
    -->
    <div class="flex flex-wrap items-end gap-3">
      <SelectField
        id="filtro-status"
        v-model="filtroEstado"
        class="w-44"
        label="Status"
        :options="opcionesDeEstado"
        @update:model-value="aplicarElFiltro"
      />
      <SelectField
        id="filtro-ambito"
        v-model="filtroAmbito"
        class="w-56"
        label="Scope"
        :options="opcionesDeAmbito"
        @update:model-value="aplicarElFiltro"
      />
      <SelectField
        id="filtro-plantilla"
        v-model="filtroTemplate"
        class="w-72"
        label="Template"
        :help="ayudaFiltroTemplate"
        :options="opcionesDeTemplate"
        placeholder="All templates"
        :disabled="cargandoOpcionesTemplate || opcionesDeTemplate.length === 0"
        @update:model-value="aplicarElFiltro"
      />
    </div>

    <InlineNotice
      v-if="error !== null"
      class="mt-6"
      :message="error"
    />

    <Button
      v-if="error !== null"
      id="reintentar-listdo"
      class="mt-3"
      variante="secundario"
      @click="cargarDocumentos"
    >
      Retry
    </Button>

    <Loading
      v-if="cargando"
      class="mt-6"
    />

    <Panel
      v-else-if="error === null"
      class="mt-6"
      title="Documents"
    >
      <EmptyState
        v-if="documentos.length === 0"
        :title="tituloEmptyState"
        :text="textoEmptyState"
      />

      <table
        v-else
        class="w-full border-collapse text-sm"
      >
        <caption class="sr-only">
          Visible documents, their status, size, and upload date
        </caption>
        <thead>
          <tr>
            <th
              scope="col"
              class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-text-3">
                Version / report
              </span>
            </th>
            <th
              scope="col"
              class="border-b border-border bg-surface-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-text-3">
                Status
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
                Uploaded
              </span>
            </th>
          </tr>
        </thead>
        <tbody>
          <template
            v-for="grupo in documentosAgrupados"
            :key="grupo.servicio"
          >
            <tr class="border-b border-border bg-surface-2">
              <th
                colspan="5"
                class="px-2 py-2 text-left font-semibold"
              >
                {{ grupo.servicio }}
              </th>
            </tr>
            <template
              v-for="grupoVersion in grupo.versiones"
              :key="`${grupo.servicio}-${grupoVersion.version}`"
            >
              <tr class="border-b border-border">
                <th
                  colspan="5"
                  class="px-4 py-1.5 text-left font-medium text-text-2"
                >
                  Version {{ grupoVersion.version }}
                </th>
              </tr>
              <tr
                v-for="documento in grupoVersion.documentos"
                :key="documento.documento_id"
                class="border-b border-border"
              >
                <th
                  scope="row"
                  class="px-2 py-1.5 text-left font-normal"
                >
                  <RouterLink
                    :to="`/documents/${documento.documento_id}`"
                    class="font-semibold text-text-2 hover:text-text focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                  >
                    {{ documento.version_servicio ? `Version ${documento.version_servicio} · ` : '' }}{{ documento.nombre_evaluacion || documento.nombre_archivo }}
                    <span class="mt-1 block text-xs text-text-3">{{ documento.fecha_reporte || '—' }} · {{ documento.nombre_archivo }} · {{ documento.owner_defecto_nombre || 'Unassigned' }}{{ documento.fecha_vencimiento ? ` · Due ${documento.fecha_vencimiento}` : '' }}</span>
                  </RouterLink>
                </th>

                <td class="px-2 py-1.5">
                  <StatusBadge
                    :text="textoDelEstado(documento.status)"
                    :tone="tonoDelEstado(documento.status)"
                  />
                </td>

                <td class="px-2 py-1.5 text-text-2">
                  {{ documento.total_paginas ?? '—' }}
                </td>

                <td class="px-2 py-1.5 text-text-2">
                  {{ fechaDe(documento.creado_en ?? null) }}
                </td>
                <td class="px-2 py-1.5">
                  <div class="flex flex-wrap gap-2">
                    <button
                      class="inline-flex h-8 items-center justify-center px-3 text-sm font-medium text-enlace hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                      type="button"
                      @click="visualizarPdf(documento.documento_id)"
                    >
                      View PDF
                    </button>
                    <RouterLink
                      class="inline-flex h-8 items-center justify-center px-3 text-sm font-medium text-enlace hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                      :to="{ path: '/risks', query: { document_id: documento.documento_id } }"
                    >View findings</RouterLink>
                    <RouterLink
                      v-if="documento.has_file"
                      class="inline-flex h-8 items-center justify-center px-3 text-sm font-medium text-enlace hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                      :to="`/documents/${documento.documento_id}`"
                    >Extract / reanalyze</RouterLink>
                    <template v-else>
                      <RouterLink
                        class="inline-flex h-8 items-center justify-center px-3 text-sm font-medium text-enlace hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                        :to="{ name: 'new-document', query: { retry_upload: documento.documento_id } }"
                      >Retry PDF upload</RouterLink>
                      <span class="text-text-3">Archive the PDF before analysis</span>
                    </template>
                    <RouterLink
                      class="inline-flex h-8 items-center justify-center px-3 text-sm font-medium text-enlace hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                      :to="{ name: 'new-document', query: { clone: documento.documento_id } }"
                    >Clone as next version</RouterLink>
                  </div>
                </td>
              </tr>
            </template>
          </template>
        </tbody>
      </table>

      <!--
        La paginacion se pinta con los metadatos que devuelve la API: la
        pagina actual, el total y si hay pagina siguiente o anterior.
      -->
      <div
        v-if="total > 0"
        class="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3"
      >
        <p class="text-xs text-text-3">
          Page {{ pagina }} of {{ totalPaginas }} · {{ total }} documents
        </p>
        <div class="flex items-center gap-2">
          <Button
            id="pagina-anterior"
            variante="fantasma"
            :disabled="!hayAnterior"
            @click="irAPagina(pagina - 1)"
          >
            Previous
          </Button>
          <Button
            id="pagina-siguiente"
            variante="fantasma"
            :disabled="!haySiguiente"
            @click="irAPagina(pagina + 1)"
          >
            Next
          </Button>
        </div>
      </div>
    </Panel>
    <Dialog
      :open="pdfPreviewOpen"
      :title="pdfPreviewTitle"
      width="amplio"
      @close="closePdfPreview"
    >
      <iframe
        v-if="pdfPreviewUrl"
        :src="pdfPreviewUrl"
        class="h-[75dvh] min-h-80 w-full border border-border"
        :title="`PDF preview: ${pdfPreviewTitle}`"
        referrerpolicy="no-referrer"
      />
    </Dialog>
  </div>
</template>
