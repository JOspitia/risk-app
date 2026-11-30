<script setup lang="ts">
/**
 * Listado de documentos (HU-09).
 *
 * La pantalla es `/documentos`. Muestra los documentos visibles con su
 * estado y su fecha, pagina con los metadatos que devuelve la API y filtra
 * por ambito, estado y plantilla.
 *
 * **El filtro vive en la URL** (CA-13): el ambito y el estado se leen de la
 * query y se escriben al cambiar, para que el enlace de la vista se pueda
 * compartir. No hay un estado suelto al lado de la URL: hay una sola fuente,
 * la URL.
 *
 * **El ambito lo decide el permiso** (SP-04): el selector solo ofrece
 * `organizacion` si la persona tiene `analisis.ver_todos`. Sin ese permiso,
 * la API responde con la lista propia: menos resultados, no un error. La
 * pantalla no inventa un 403.
 *
 * **Los parametros fuera de rango se recortan, no se rechazan** (SP-05 a
 * SP-07): los recorta la API. Si la pagina esta mas alla del total, la
 * lista sale vacia con los metadatos correctos, y eso no es un error.
 *
 * **La ruta del bucket no se pide ni se muestra** (CA-14): el DTO no la
 * trae y esta pantalla tampoco la busca.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { cliente, errorDeLaRespuesta } from '@/api/cliente'
import AvisoEnLinea from '@/components/AvisoEnLinea.vue'
import Boton from '@/components/Boton.vue'
import EnlaceBoton from '@/components/EnlaceBoton.vue'
import CampoSeleccion from '@/components/CampoSeleccion.vue'
import Cargando from '@/components/Cargando.vue'
import Dialogo from '@/components/Dialogo.vue'
import EstadoVacio from '@/components/EstadoVacio.vue'
import InsigniaEstado from '@/components/InsigniaEstado.vue'
import Panel from '@/components/Panel.vue'
import { listarOpcionesFiltroPlantillas, type OpcionFiltroPlantilla } from '@/services/plantillas'
import { usePermisosStore } from '@/stores/permisos'

/** El estado por el que se puede filtrar. */
type EstadoFiltro = 'todos' | 'en_proceso' | 'completado' | 'error' | 'interrumpido'

/** El ambito por el que se puede filtrar. */
type AmbitoFiltro = 'mis_documentos' | 'organizacion'

/**
 * Un documento del listado.
 *
 * Son los campos que la tabla muestra. El DTO del backend no expone la ruta
 * del bucket (CA-14), y esta pantalla no la busca.
 */
type Documento = {
  documento_id: string
  nombre_archivo: string
  total_paginas: number
  estado: string
  creado_en?: string | null
  servicio?: string | null
  version_servicio?: string | null
  nombre_evaluacion?: string | null
  owner_defecto_nombre?: string | null
  fecha_reporte?: string | null
  fecha_vencimiento?: string | null
}

type GrupoServicio = { servicio: string; versiones: { version: string; documentos: Documento[] }[] }

/** Los estados por los que se filtra, con su texto. */
const ESTADOS: { valor: EstadoFiltro; texto: string }[] = [
  { valor: 'todos', texto: 'All' },
  { valor: 'en_proceso', texto: 'In progress' },
  { valor: 'completado', texto: 'Completed' },
  { valor: 'error', texto: 'Error' },
  { valor: 'interrumpido', texto: 'Interrupted' },
]

/** Los ambitos por los que se filtra, con su texto. */
const AMBITOS: { valor: AmbitoFiltro; texto: string }[] = [
  { valor: 'mis_documentos', texto: 'My documents' },
  { valor: 'organizacion', texto: 'Organization' },
]

/** El tamano de pagina por defecto (HU-09, seccion 4). */
const TAMANO_POR_DEFECTO = 20
/** El tamano maximo que acepta la API. */
const TAMANO_MAXIMO = 100
const UUID_VALIDO = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

const route = useRoute()
const router = useRouter()
const permisos = usePermisosStore()

/** Los documentos de la pagina que se esta viendo. */
const documentos = ref<Documento[]>([])
/** La pantalla esta pidiendo el listado. */
const cargando = ref(true)
/** El mensaje de la API, si la consulta fallo. Vive en la pantalla. */
const error = ref<string | null>(null)

/** El filtro por estado. Lo que devuelve el selector. */
const filtroEstado = ref('todos')
/** El filtro por ambito. Lo que devuelve el selector. */
const filtroAmbito = ref('mis_documentos')
/** El filtro por plantilla: su identificador. */
const filtroPlantilla = ref('')
/** Versiones disponibles: se resuelven desde analisis vigentes e historicos. */
const opcionesFiltroPlantillas = ref<OpcionFiltroPlantilla[]>([])
const cargandoOpcionesPlantilla = ref(true)
const errorOpcionesPlantilla = ref<string | null>(null)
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
const pdfPreviewAbierto = ref(false)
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
  // Los permisos son de la sesion y se consultan una vez. Sin esto, quien
  // entra directo a esta pantalla tendria la lista vacia y el boton de
  // carga no se mostraria nunca.
  void permisos.cargar()
  leerElFiltroDeLaUrl()
  void cargarDocumentos()
  void cargarOpcionesPlantilla()
})

// El filtro vive en la URL: si la URL cambia, el listado se vuelve a pedir.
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
    const primero = valor[0]
    return typeof primero === 'string' ? primero : ''
  }
  return ''
}

async function cargarOpcionesPlantilla(): Promise<void> {
  cargandoOpcionesPlantilla.value = true
  errorOpcionesPlantilla.value = null
  try {
    opcionesFiltroPlantillas.value = await listarOpcionesFiltroPlantillas()
  } catch (fallo) {
    errorOpcionesPlantilla.value =
      fallo instanceof Error ? fallo.message : 'Could not load templates.'
  } finally {
    cargandoOpcionesPlantilla.value = false
  }
}

const opcionesDePlantilla = computed(() =>
  opcionesFiltroPlantillas.value.map((opcion) => ({
    valor: opcion.plantilla_id,
    texto: `${opcion.nombre} · v${opcion.version} · ${opcion.analisis} analyses${opcion.es_del_sistema ? ' · system' : ''}`,
  })),
)

const ayudaFiltroPlantilla = computed(() => {
  if (errorOpcionesPlantilla.value !== null) return errorOpcionesPlantilla.value
  if (cargandoOpcionesPlantilla.value) return 'Loading template versions...'
  if (opcionesDePlantilla.value.length === 0) {
    return 'No analyses are associated with a template version yet.'
  }
  return 'Filter by the version used for analysis, including history.'
})

/** El texto de un estado es uno de los que acepta el filtro. */
function esEstado(valor: string): valor is EstadoFiltro {
  return ESTADOS.some((estado) => estado.valor === valor)
}

/** El texto de un ambito es uno de los que acepta el filtro. */
function esAmbito(valor: string): valor is AmbitoFiltro {
  return AMBITOS.some((ambito) => ambito.valor === valor)
}

/**
 * Lee el filtro de la URL.
 *
 * Lo que no esta en la URL es el valor por defecto: un enlace con un filtro
 * que no existe se abre con el filtro de siempre, no con un error.
 */
function leerElFiltroDeLaUrl(): void {
  const estado = valorDeLaQuery('filtro_estado')
  filtroEstado.value = esEstado(estado) ? estado : 'todos'

  const ambito = valorDeLaQuery('filtro_ambito')
  filtroAmbito.value = esAmbito(ambito) ? ambito : 'mis_documentos'

  const plantilla = valorDeLaQuery('filtro_plantilla')
  filtroPlantilla.value = UUID_VALIDO.test(plantilla) ? plantilla : ''

  const paginaDeLaUrl = Number.parseInt(valorDeLaQuery('page'), 10)
  pagina.value = Number.isFinite(paginaDeLaUrl) && paginaDeLaUrl > 0 ? paginaDeLaUrl : 1

  const tamanoDeLaUrl = Number.parseInt(valorDeLaQuery('size'), 10)
  tamano.value =
    Number.isFinite(tamanoDeLaUrl) && tamanoDeLaUrl > 0
      ? Math.min(tamanoDeLaUrl, TAMANO_MAXIMO)
      : TAMANO_POR_DEFECTO
}

/** El estado validado: el que se manda a la API. */
function estadoParaLaApi(): EstadoFiltro {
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
 * lo abre ve la misma lista (CA-13).
 */
async function escribirElFiltroEnLaUrl(): Promise<void> {
  const query: Record<string, string> = {
    filtro_estado: estadoParaLaApi(),
    filtro_ambito: ambitoParaLaApi(),
    page: String(pagina.value),
    size: String(tamano.value),
  }
  if (filtroPlantilla.value !== '') {
    query['filtro_plantilla'] = filtroPlantilla.value
  }
  await router.replace({ query })
}

/** Aplica el filtro: se escribe en la URL y el listado se vuelve a pedir. */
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
 * Pide el listado de documentos con el filtro y la pagina que se ven.
 *
 * Los parametros fuera de rango los recorta la API (SP-05 a SP-07): aqui no
 * se rechazan, se mandan tal cual.
 */
async function cargarDocumentos(): Promise<void> {
  cargando.value = true
  error.value = null
  try {
    const respuesta = await cliente.GET('/api/v1/documentos', {
      params: {
        query: {
          page: pagina.value,
          size: tamano.value,
          filtro_estado: estadoParaLaApi(),
          filtro_ambito: ambitoParaLaApi(),
          ...(filtroPlantilla.value === ''
            ? {}
            : { filtro_plantilla: filtroPlantilla.value }),
        },
      },
    })
    if (!respuesta.response.ok) {
      throw errorDeLaRespuesta(respuesta.error, respuesta.response.status)
    }

    // El envelope trae la pagina con sus documentos y, al lado, los
    // metadatos de la pagina (SKILL.md 8).
    const cuerpo = respuesta.data
    documentos.value = cuerpo?.data?.documentos ?? []
    total.value = cuerpo?.total ?? documentos.value.length
    tamano.value = cuerpo?.size ?? tamano.value
    pagina.value = cuerpo?.page ?? pagina.value
    totalPaginas.value = cuerpo?.totalPages ?? Math.ceil(total.value / tamano.value)
    haySiguiente.value = cuerpo?.hasNext ?? false
    hayAnterior.value = cuerpo?.hasPrevious ?? false
  } catch (fallo) {
    error.value =
      fallo instanceof Error
        ? fallo.message
        : 'Could not load documents. Check your connection and try again.'
  } finally {
    cargando.value = false
  }
}

/** El texto que dice el estado de un documento. */
function textoDelEstado(estado: string): string {
  switch (estado) {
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
      return estado
  }
}

/** El color de la insignia del estado. */
function tonoDelEstado(
  estado: string,
): 'exito' | 'alerta' | 'error' | 'info' | 'neutro' {
  switch (estado) {
    case 'completado':
      return 'exito'
    case 'error':
      return 'error'
    case 'interrumpido':
    case 'en_cola':
      return 'alerta'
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
const puedeAnalizar = computed(() => permisos.tiene('documentos.analizar'))

/**
 * El ambito que se ofrece.
 *
 * `organizacion` solo si la persona tiene `analisis.ver_todos`: sin ese
 * permiso la API responde con la lista propia (SP-04).
 */
const opcionesDeAmbito = computed(() =>
  AMBITOS.filter(
    (ambito) => ambito.valor === 'mis_documentos' || permisos.tiene('analisis.ver_todos'),
  ),
)

/** Los estados que se ofrecen. */
const opcionesDeEstado = computed(() => ESTADOS)

/**
 * El texto no promete lo que la persona no puede hacer: sin el permiso de
 * analizar, la carga no existe para ella.
 */
const textoEstadoVacio = computed(() => {
  if (total.value > 0) {
    return 'There are no documents on this page. Return to the first page to view them.'
  }
  return puedeAnalizar.value
    ? 'Upload a PDF. It is validated in your browser and archived in your organization’s private storage. The document is registered as soon as it is uploaded.'
    : 'Uploading a document to this organization requires the documentos.analizar permission.'
})

/** El titulo del estado vacio: hay documentos o falta esta pagina. */
const tituloEstadoVacio = computed(() =>
  total.value > 0 ? 'No documents on this page' : 'No documents yet',
)

async function visualizarPdf(documentoId: string): Promise<void> {
  try {
    const respuesta = await cliente.GET('/api/v1/documentos/{documento_id}/descarga', {
      params: { path: { documento_id: documentoId } },
    })
    if (!respuesta.response.ok) throw errorDeLaRespuesta(respuesta.error, respuesta.response.status)
    const urlFirmada = respuesta.data?.data?.url_firmada
    if (urlFirmada) {
      const urlPreview = new URL(urlFirmada)
      urlPreview.searchParams.delete('download')
      pdfPreviewUrl.value = urlPreview.toString()
      pdfPreviewTitle.value = documentos.value.find((documento) => documento.documento_id === documentoId)?.nombre_archivo
        ?? 'Report preview'
      pdfPreviewAbierto.value = true
    }
  } catch (fallo) {
    error.value = fallo instanceof Error ? fallo.message : 'Could not open the report PDF.'
  }
}

function cerrarVistaPreviaPdf(): void {
  pdfPreviewAbierto.value = false
  pdfPreviewUrl.value = ''
}
</script>

<template>
  <div class="space-y-6">
    <header class="flex flex-wrap items-end justify-between gap-4 border-b border-borde pb-4">
      <div>
        <h1 class="text-xl font-semibold text-texto">
          Services and pentests
        </h1>
        <p class="mt-1 text-sm text-texto-3">
          History grouped by service, version, and report.
        </p>
      </div>
      <RouterLink
        v-if="puedeAnalizar"
        to="/documentos/nuevo"
        class="inline-flex h-8 items-center border border-transparent bg-primario px-3 text-sm font-medium text-white hover:bg-primario-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primario"
      >
        + Upload report
      </RouterLink>
    </header>

    <!--
      Los filtros viven en la URL: por eso estan arriba de la tabla y no
      dentro de ella. Cambiar un filtro escribe en la query y el listado se
      vuelve a pedir.
    -->
    <div class="flex flex-wrap items-end gap-3">
      <CampoSeleccion
        id="filtro-estado"
        v-model="filtroEstado"
        class="w-44"
        etiqueta="Status"
        :opciones="opcionesDeEstado"
        @update:model-value="aplicarElFiltro"
      />
      <CampoSeleccion
        id="filtro-ambito"
        v-model="filtroAmbito"
        class="w-56"
        etiqueta="Scope"
        :opciones="opcionesDeAmbito"
        @update:model-value="aplicarElFiltro"
      />
      <CampoSeleccion
        id="filtro-plantilla"
        v-model="filtroPlantilla"
        class="w-72"
        etiqueta="Template"
        :ayuda="ayudaFiltroPlantilla"
        :opciones="opcionesDePlantilla"
        placeholder="All templates"
        :deshabilitado="cargandoOpcionesPlantilla || opcionesDePlantilla.length === 0"
        @update:model-value="aplicarElFiltro"
      />
    </div>

    <AvisoEnLinea
      v-if="error !== null"
      class="mt-6"
      :mensaje="error"
    />

    <Boton
      v-if="error !== null"
      id="reintentar-listado"
      class="mt-3"
      variante="secundario"
      @click="cargarDocumentos"
    >
      Retry
    </Boton>

    <Cargando
      v-if="cargando"
      class="mt-6"
    />

    <Panel
      v-else-if="error === null"
      class="mt-6"
      titulo="Documents"
    >
      <EstadoVacio
        v-if="documentos.length === 0"
        :titulo="tituloEstadoVacio"
        :texto="textoEstadoVacio"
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
              class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-texto-3">
                Version / report
              </span>
            </th>
            <th
              scope="col"
              class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-texto-3">
                Status
              </span>
            </th>
            <th
              scope="col"
              class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-texto-3">
                Pages
              </span>
            </th>
            <th
              scope="col"
              class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
            >
              <span class="text-xs uppercase tracking-wide text-texto-3">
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
            <tr class="border-b border-borde bg-superficie-2">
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
              <tr class="border-b border-borde">
                <th
                  colspan="5"
                  class="px-4 py-1.5 text-left font-medium text-texto-2"
                >
                  Version {{ grupoVersion.version }}
                </th>
              </tr>
              <tr
                v-for="documento in grupoVersion.documentos"
                :key="documento.documento_id"
                class="border-b border-borde"
              >
                <th
                  scope="row"
                  class="px-2 py-1.5 text-left font-normal"
                >
                  <RouterLink
                    :to="`/documentos/${documento.documento_id}`"
                    class="font-semibold text-texto-2 hover:text-texto focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primario"
                  >
                    {{ documento.version_servicio ? `Version ${documento.version_servicio} · ` : '' }}{{ documento.nombre_evaluacion || documento.nombre_archivo }}
                    <span class="mt-1 block text-xs text-texto-3">{{ documento.fecha_reporte || '—' }} · {{ documento.nombre_archivo }} · {{ documento.owner_defecto_nombre || 'Unassigned' }}{{ documento.fecha_vencimiento ? ` · Due ${documento.fecha_vencimiento}` : '' }}</span>
                  </RouterLink>
                </th>

                <td class="px-2 py-1.5">
                  <InsigniaEstado
                    :texto="textoDelEstado(documento.estado)"
                    :tono="tonoDelEstado(documento.estado)"
                  />
                </td>

                <td class="px-2 py-1.5 text-texto-2">
                  {{ documento.total_paginas ?? '—' }}
                </td>

                <td class="px-2 py-1.5 text-texto-2">
                  {{ fechaDe(documento.creado_en ?? null) }}
                </td>
                <td class="px-2 py-1.5">
                  <div class="flex flex-wrap justify-end gap-2">
                    <Boton
                      variante="fantasma"
                      @click="visualizarPdf(documento.documento_id)"
                    >
                      View PDF
                    </Boton>
                    <EnlaceBoton
                      :to="{ path: '/riesgos', query: { documento_id: documento.documento_id } }"
                    >
                      View findings
                    </EnlaceBoton>
                    <EnlaceBoton
                      :to="`/documentos/${documento.documento_id}`"
                    >
                      Extract / reanalyze
                    </EnlaceBoton>
                    <EnlaceBoton
                      :to="{ name: 'documento-nuevo', query: { clonar: documento.documento_id } }"
                    >
                      Clone as next version
                    </EnlaceBoton>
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
        class="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-borde pt-3"
      >
        <p class="text-xs text-texto-3">
          Page {{ pagina }} of {{ totalPaginas }} · {{ total }} documents
        </p>
        <div class="flex items-center gap-2">
          <Boton
            id="pagina-anterior"
            variante="fantasma"
            :deshabilitado="!hayAnterior"
            @click="irAPagina(pagina - 1)"
          >
            Previous
          </Boton>
          <Boton
            id="pagina-siguiente"
            variante="fantasma"
            :deshabilitado="!haySiguiente"
            @click="irAPagina(pagina + 1)"
          >
            Next
          </Boton>
        </div>
      </div>
    </Panel>
    <Dialogo
      :abierto="pdfPreviewAbierto"
      :titulo="pdfPreviewTitle"
      ancho="amplio"
      @cerrar="cerrarVistaPreviaPdf"
    >
      <iframe
        v-if="pdfPreviewUrl"
        :src="pdfPreviewUrl"
        class="h-[75dvh] min-h-80 w-full border border-borde"
        :title="`PDF preview: ${pdfPreviewTitle}`"
        referrerpolicy="no-referrer"
      />
    </Dialogo>
  </div>
</template>
