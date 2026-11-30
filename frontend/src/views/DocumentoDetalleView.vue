<script setup lang="ts">
/**
 * Detalle de un documento (HU-09).
 *
 * La pantalla es `/documentos/:id`. Muestra el documento con su estado, su
 * resultado (el resumen ejecutivo, los riesgos y los resumenes por bloque) y
 * el boton de descarga.
 *
 * **El analisis puede no existir todavia** (CA-11): un documento en proceso o
 * en error responde 404 en el endpoint de analisis. La pantalla entonces
 * muestra el estado del documento y su avance: **nunca un analisis vacio**.
 *
 * **La descarga va por URL firmada** (CA-07): el backend genera una URL de
 * una hora y el navegador abre esa URL. Si el almacenamiento responde 400 o
 * 403, el enlace expiro y la pantalla pide uno nuevo (SP-10).
 *
 * **La ruta del bucket no se pide ni se muestra** (CA-14): el DTO no la
 * trae y esta pantalla tampoco la busca.
 *
 * Lo que si es de HU-07 es la **entrada al analisis**: el boton lleva a la
 * pantalla que dispara el pipeline en el navegador. Y lo que es de HU-10 es la
 * **entrada al reanálisis**: la accion **solo** se ofrece cuando la plantilla
 * cambio desde el analisis anterior y la persona tiene el permiso de analizar
 * (CA-04). Sin las dos condiciones, la accion no aparece.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { cliente, ErrorApi, errorDeLaRespuesta } from '@/api/cliente'
import AvisoEnLinea from '@/components/AvisoEnLinea.vue'
import BarraProgreso from '@/components/BarraProgreso.vue'
import Boton from '@/components/Boton.vue'
import Cargando from '@/components/Cargando.vue'
import Dialogo from '@/components/Dialogo.vue'
import EstadoVacio from '@/components/EstadoVacio.vue'
import InsigniaEstado from '@/components/InsigniaEstado.vue'
import Panel from '@/components/Panel.vue'
import { encolarDocumento } from '@/services/colaAnalisis'
import { etiquetaConfianza } from '@/shared/confianza'
import { evaluarReanalisis, type EstadoReanalisis } from '@/services/reanalisis'
import { usePermisosStore } from '@/stores/permisos'

/**
 * El documento: lo que el detalle muestra del archivo y de su estado.
 *
 * El DTO del backend no expone la ruta del bucket (CA-14), y esta pantalla
 * no la busca.
 */
type Documento = {
  documento_id: string
  nombre_archivo: string
  total_paginas: number
  estado: string
  error_mensaje?: string | null
  tiene_archivo: boolean
  creado_en?: string | null
  trabajo?: Trabajo | null
}

/** El ultimo trabajo del documento: su avance (CA-10). */
type Trabajo = {
  estado: string
  progreso: number
  paso_actual?: string | null
  duracion_ms?: number | null
}

/**
 * Un riesgo del analisis, con los campos que la pantalla muestra.
 *
 * El backend los manda como `list[dict]`: la forma la fija el pipeline
 * (`docs/CONTRATO-RESULTADO-ANALISIS.md`), no el DTO de la API. Por eso los
 * campos se leen con una comprobacion: lo que no llega con la forma
 * esperada no se muestra, y la pantalla no se rompe.
 */
type Riesgo = {
  clave: string
  titulo: string
  descripcion: string
  datos: Record<string, unknown>
  evidencia: { paginas: number[]; cita: string }
  confianza: string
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
  riesgos: Riesgo[]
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
const permisos = usePermisosStore()

/** El documento que se muestra. */
const documento = ref<Documento | null>(null)
/** La pantalla esta pidiendo el documento. */
const cargando = ref(true)
/** El mensaje de la API, si la consulta del documento fallo. */
const error = ref<string | null>(null)

/** El analisis del documento, si ya existe. */
const analisis = ref<Analisis | null>(null)
/** La pantalla esta pidiendo el analisis. */
const cargandoAnalisis = ref(true)
/** El mensaje de la API, si la consulta del analisis fallo. */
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
 * Lo trae el detalle: el ultimo trabajo del documento.
 */
const avance = computed<Trabajo | null>(() => documento.value?.trabajo ?? null)

/** Se esta generando el enlace de descarga. */
const descargando = ref(false)
/** El mensaje de la API, si la descarga fallo. */
const errorDescarga = ref<string | null>(null)
/** El aviso de la ultima descarga. */
const avisoDescarga = ref<string | null>(null)
const dialogoEliminarAbierto = ref(false)
const eliminando = ref(false)
const errorEliminar = ref<string | null>(null)

/** El documento que se muestra: lo dice la ruta. */
const documentoId = computed(() => {
  const valor = route.params['id']
  if (Array.isArray(valor)) return valor[0] ?? ''
  return valor ?? ''
})

/**
 * El estado del reanálisis.
 *
 * Es una consulta de solo lectura: la API dice si el documento se puede
 * reanalizar y por que no. La accion se ofrece con esa respuesta (CA-04),
 * sin depender de la consulta de resultados.
 */
const estadoReanalisis = ref<EstadoReanalisis | null>(null)

/** Consulta si el documento se puede reanalizar con la plantilla vigente. */
async function consultarElEstadoDeReanalisis(): Promise<void> {
  try {
    const respuesta = await cliente.GET('/api/v1/documentos/{documento_id}/reanalisis', {
      params: { path: { documento_id: documentoId.value } },
    })
    if (!respuesta.response.ok) {
      throw errorDeLaRespuesta(respuesta.error, respuesta.response.status)
    }
    estadoReanalisis.value = evaluarReanalisis(respuesta.data?.data)
  } catch {
    // Si el estado no se puede consultar, la accion no se ofrece: un permiso
    // ausente se deniega (regla 2.2 de AGENTS.md).
    estadoReanalisis.value = { sePuede: false, mensaje: null }
  }
}

onMounted(() => {
  void permisos.cargar()
  void cargar()
})

// El mismo componente sirve para otro documento: al cambiar el id de la
// ruta, se vuelve a cargar todo.
watch(documentoId, () => {
  void cargar()
})

/** El texto de un fallo cualquiera, para la persona que lo lee. */
function mensajeDe(fallo: unknown, porDefecto: string): string {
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
    const respuesta = await cliente.GET('/api/v1/documentos/{documento_id}', {
      params: { path: { documento_id: documentoId.value } },
    })
    if (!respuesta.response.ok) {
      throw errorDeLaRespuesta(respuesta.error, respuesta.response.status)
    }
    documento.value = respuesta.data?.data ?? null
  } catch (fallo) {
    documento.value = null
    error.value = mensajeDe(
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
    const respuesta = await cliente.GET('/api/v1/documentos/{documento_id}/analisis', {
      params: { path: { documento_id: documentoId.value } },
    })
    if (respuesta.response.status === 404) {
      analisis.value = null
      analisisAusente.value = true
      return
    }
    if (!respuesta.response.ok) {
      throw errorDeLaRespuesta(respuesta.error, respuesta.response.status)
    }
    const datos = respuesta.data?.data
    if (datos === null || datos === undefined) {
      analisis.value = null
      return
    }
    analisis.value = {
      ...datos,
      riesgos: (datos.riesgos ?? []).flatMap((riesgo) => {
        const normalizado = normalizarRiesgo(riesgo)
        return normalizado === null ? [] : [normalizado]
      }),
    }
    await cargarBloques()
  } catch (fallo) {
    analisis.value = null
    errorAnalisis.value = mensajeDe(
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
  const evidencia = riesgo['evidencia']
  if (typeof evidencia !== 'object' || evidencia === null || Array.isArray(evidencia)) return null
  const evidenciaObjeto = evidencia as Record<string, unknown>
  const paginas = evidenciaObjeto['paginas']
  if (
    typeof riesgo['clave'] !== 'string' ||
    typeof riesgo['titulo'] !== 'string' ||
    typeof riesgo['descripcion'] !== 'string' ||
    (typeof riesgo['confianza'] !== 'string' && riesgo['confianza'] !== null) ||
    !Array.isArray(paginas) ||
    !paginas.every((pagina) => typeof pagina === 'number')
  ) {
    return null
  }
  const datos = riesgo['datos']
  return {
    clave: riesgo['clave'],
    titulo: riesgo['titulo'],
    descripcion: riesgo['descripcion'],
    datos: typeof datos === 'object' && datos !== null && !Array.isArray(datos)
      ? datos as Record<string, unknown>
      : {},
    evidencia: {
      paginas,
      cita: typeof evidenciaObjeto['cita'] === 'string' ? evidenciaObjeto['cita'] : '',
    },
    confianza: typeof riesgo['confianza'] === 'string' ? riesgo['confianza'] : '',
  }
}

/** Pide una pagina de bloques con los datos que originaron cada riesgo. */
async function cargarBloques(): Promise<void> {
  cargandoBloques.value = true
  errorBloques.value = null
  try {
    const respuesta = await cliente.GET('/api/v1/documentos/{documento_id}/bloques', {
      params: {
        path: { documento_id: documentoId.value },
        query: { page: paginaBloques.value, size: tamanoPaginaBloques },
      },
    })
    if (!respuesta.response.ok) {
      throw errorDeLaRespuesta(respuesta.error, respuesta.response.status)
    }
    const pagina = respuesta.data
    bloques.value = pagina?.data?.bloques ?? []
    totalBloques.value = pagina?.total ?? 0
  } catch (fallo) {
    bloques.value = []
    errorBloques.value = mensajeDe(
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
 * baja el navegador directamente del almacenamiento privado.
 */
async function pedirElEnlace(): Promise<{ url: string; caduca: number } | null> {
  const respuesta = await cliente.GET('/api/v1/documentos/{documento_id}/descarga', {
    params: { path: { documento_id: documentoId.value } },
  })
  if (!respuesta.response.ok) {
    throw errorDeLaRespuesta(respuesta.error, respuesta.response.status)
  }
  const datos = respuesta.data?.data
  if (datos === null || datos === undefined) {
    return null
  }
  return { url: datos.url_firmada, caduca: datos.caduca_en }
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
    errorDescarga.value = mensajeDe(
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
 * Si el almacenamiento responde 400 o 403, el enlace expiro (SP-10): se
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
    const estado = fallo instanceof ErrorApi ? fallo.estado : 0
    if (estado === 400 || estado === 403) {
      try {
        const nuevo = await pedirElEnlace()
        if (nuevo !== null) {
          abrirElEnlace(nuevo.url)
          avisoDescarga.value = 'El enlace anterior ya no servia: se genero uno nuevo.'
          return
        }
      } catch (segundoFallo) {
        errorDescarga.value = mensajeDe(
          segundoFallo,
          'Could not create a download link. Check your connection and try again.',
        )
        return
      }
    }
    errorDescarga.value = mensajeDe(
      fallo,
      'Could not create a download link. Check your connection and try again.',
    )
  } finally {
    descargando.value = false
  }
}

/** Lanza el analisis del documento (HU-07). */
function analizar(): void {
  void router.push({ name: 'documento-analisis', params: { id: documentoId.value } })
}

/** Lanza el reanálisis con la plantilla vigente (HU-10). */
function reanalizar(): void {
  void router.push({ name: 'documento-reanalisis', params: { id: documentoId.value } })
}

/** Encola el documento para el analisis local (HU-08). */
function encolarAnalisis(): void {
  const cola = encolarDocumento(documentoId.value)
  if (cola[0] === documentoId.value) analizar()
}

/** Abre la confirmacion explicita del borrado irreversible (HU-12, CA-09). */
function pedirConfirmacionDeBorrado(): void {
  errorEliminar.value = null
  dialogoEliminarAbierto.value = true
}

/** Elimina el documento y su archivo; al terminar vuelve al listado. */
async function eliminarDocumento(): Promise<void> {
  eliminando.value = true
  errorEliminar.value = null
  try {
    const respuesta = await cliente.DELETE('/api/v1/documentos/{documento_id}', {
      params: { path: { documento_id: documentoId.value } },
    })
    if (!respuesta.response.ok) {
      throw errorDeLaRespuesta(respuesta.error, respuesta.response.status)
    }
    dialogoEliminarAbierto.value = false
    await router.push({ name: 'documentos' })
  } catch (fallo) {
    errorEliminar.value = mensajeDe(
      fallo,
      'Could not delete the document. The file and record have not changed.',
    )
  } finally {
    eliminando.value = false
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

/** El tono de la insignia de la confianza de un riesgo. */
function tonoDeConfianza(confianza: string): 'exito' | 'alerta' | 'neutro' {
  if (confianza === 'high' || confianza === 'alta') return 'exito'
  if (confianza === 'medium' || confianza === 'media') return 'alerta'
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
    permisos.tiene('documentos.analizar') &&
    documento.value !== null &&
    documento.value.estado !== 'completado',
)

/** Se puede descargar: el permiso lo exige (CA-08). */
const puedeDescargar = computed(() => permisos.tiene('archivos.descargar'))

/** El permiso se vuelve a validar en el caso de uso; aqui solo oculta la accion. */
const puedeEliminar = computed(
  () => documento.value !== null && permisos.tiene('documentos.borrar'),
)

/**
 * Se puede reanalizar: la API lo dice y la persona tiene el permiso (CA-04).
 *
 * Son las dos condiciones: sin permiso la accion no se ofrece, y si la
 * plantilla no cambio desde el analisis anterior tampoco hay nada que
 * reanalizar.
 */
const puedeReanalizar = computed(
  () => estadoReanalisis.value?.sePuede === true && permisos.tiene('documentos.analizar'),
)

/**
 * El mensaje de la pantalla sin analisis.
 *
 * Depende del estado del documento: un documento en proceso va a tener
 * analisis, y uno en error no lo va a tener nunca.
 */
const mensajeSinAnalisis = computed(() => {
  const estado = documento.value?.estado
  if (estado === 'en_proceso') {
    return 'Analysis is in progress. The executive summary and findings will appear here when it is complete.'
  }
  if (estado === 'error') {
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
    <header class="flex flex-wrap items-start justify-between gap-4 border-b border-borde pb-4">
      <div>
        <h1 class="text-xl font-semibold text-texto">
          {{ documento?.nombre_archivo ?? 'Documento' }}
        </h1>
        <p class="mt-1 text-sm text-texto-3">
          Analysis status and results.
        </p>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <Boton
          v-if="puedeDescargar"
          id="previsualizar-documento"
          variante="secundario"
          :deshabilitado="descargando"
          @click="previsualizar"
        >
          {{ descargando ? 'Preparing...' : 'Preview' }}
        </Boton>
        <Boton
          v-if="puedeDescargar"
          id="descargar-documento"
          variante="secundario"
          :deshabilitado="descargando"
          @click="descargar"
        >
          {{ descargando ? 'Preparing...' : 'Download original' }}
        </Boton>
        <Boton
          v-if="puedeAnalizar"
          id="analizar-desde-detalle"
          variante="primario"
          @click="analizar"
        >
          Analyze document
        </Boton>
        <Boton
          v-if="puedeAnalizar"
          id="encolar-analisis"
          variante="secundario"
          @click="encolarAnalisis"
        >
          Queue analysis
        </Boton>
        <Boton
          v-if="puedeReanalizar"
          id="reanalizar-desde-detalle"
          variante="secundario"
          @click="reanalizar"
        >
          Reanalyze with the current template
        </Boton>
        <Boton
          v-if="puedeEliminar"
          id="eliminar-documento"
          variante="peligro"
          @click="pedirConfirmacionDeBorrado"
        >
          Delete document
        </Boton>
      </div>
    </header>

    <AvisoEnLinea
      v-if="errorEliminar !== null"
      class="mt-6"
      :mensaje="errorEliminar"
    />

    <Dialogo
      :abierto="dialogoEliminarAbierto"
      titulo="Delete document"
      @cerrar="dialogoEliminarAbierto = false"
    >
      <p class="text-sm text-texto-2">
        This document and its original file will be permanently deleted from storage.
        This action cannot be undone.
      </p>
      <template #acciones>
        <Boton
          variante="secundario"
          :deshabilitado="eliminando"
          @click="dialogoEliminarAbierto = false"
        >
          Cancel
        </Boton>
        <Boton
          id="confirmar-eliminar-documento"
          variante="peligro"
          :deshabilitado="eliminando"
          @click="eliminarDocumento"
        >
          {{ eliminando ? 'Deleting...' : 'Delete permanently' }}
        </Boton>
      </template>
    </Dialogo>

    <AvisoEnLinea
      v-if="error !== null"
      class="mt-6"
      :mensaje="error"
    />

    <AvisoEnLinea
      v-if="avisoDescarga !== null"
      class="mt-6"
      :mensaje="avisoDescarga"
      tono="alerta"
    />

    <AvisoEnLinea
      v-if="errorDescarga !== null"
      class="mt-6"
      :mensaje="errorDescarga"
    />

    <Cargando
      v-if="cargando"
      class="mt-6"
    />

    <template v-else-if="error === null">
      <Panel titulo="Document">
        <dl class="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <dt class="text-xs uppercase tracking-wide text-texto-3">
              Status
            </dt>
            <dd class="mt-1">
              <InsigniaEstado
                :texto="textoDelEstado(documento?.estado ?? '')"
                :tono="tonoDelEstado(documento?.estado ?? '')"
              />
            </dd>
          </div>
          <div>
            <dt class="text-xs uppercase tracking-wide text-texto-3">
              Pages
            </dt>
            <dd class="mt-1 text-sm text-texto-2">
              {{ documento?.total_paginas ?? '—' }}
            </dd>
          </div>
          <div>
            <dt class="text-xs uppercase tracking-wide text-texto-3">
              Uploaded
            </dt>
            <dd class="mt-1 text-sm text-texto-2">
              {{ fechaDe(documento?.creado_en ?? null) }}
            </dd>
          </div>
        </dl>

        <AvisoEnLinea
          v-if="documento?.estado === 'error' && documento.error_mensaje != null"
          class="mt-3"
          :mensaje="documento.error_mensaje"
        />
      </Panel>

      <!--
        El avance de un documento que esta en proceso (CA-10). El progreso
        vive en el trabajo, no en el documento.
      -->
      <Panel
        v-if="avance !== null"
        titulo="Progress"
      >
        <BarraProgreso
          :porcentaje="avance.progreso"
          etiqueta="Analysis progress"
        />
        <p
          class="mt-2 text-sm text-texto-2"
          role="status"
        >
          {{ avance.paso_actual ?? 'Waiting for the next step' }}
        </p>
        <p class="mt-1 text-xs text-texto-3">
          {{ textoDelEstado(avance.estado) }} · Duration: {{ duracionDe(avance.duracion_ms ?? null) }}
        </p>
      </Panel>

      <Panel :titulo="tituloDelResultado">
        <Cargando v-if="cargandoAnalisis" />

        <AvisoEnLinea
          v-else-if="errorAnalisis !== null"
          :mensaje="errorAnalisis"
        />

        <!--
          El analisis todavia no existe (CA-11): se dice, pero no se inventa
          un analisis vacio.
        -->
        <EstadoVacio
          v-else-if="analisis === null"
          :titulo="tituloDelResultado"
          :texto="mensajeSinAnalisis"
        />

        <template v-else>
          <h2 class="text-base font-semibold text-texto">
            Executive summary
          </h2>
          <p class="mt-1 text-sm text-texto-2">
            {{ analisis.resumen_ejecutivo ?? 'No executive summary' }}
          </p>

          <h2 class="mt-4 text-base font-semibold text-texto">
            Vulnerabilities
          </h2>

          <EstadoVacio
            v-if="analisis.riesgos.length === 0"
            titulo="No vulnerabilities found"
            texto="The model found no vulnerabilities in this document. This does not mean that none exist."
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
                  class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
                >
                  <span class="text-xs uppercase tracking-wide text-texto-3">
                    Vulnerability
                  </span>
                </th>
                <th
                  scope="col"
                  class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
                >
                  <span class="text-xs uppercase tracking-wide text-texto-3">
                    Confidence
                  </span>
                </th>
                <th
                  scope="col"
                  class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
                >
                  <span class="text-xs uppercase tracking-wide text-texto-3">
                    Evidence
                  </span>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="riesgo in analisis.riesgos"
                :key="riesgo.clave"
                class="border-b border-borde"
              >
                <td class="px-2 py-1.5 align-top">
                  <p class="font-semibold text-texto-2">
                    {{ riesgo.titulo }}
                  </p>
                  <p class="text-texto-2">
                    {{ riesgo.descripcion }}
                  </p>
                  <pre
                    v-if="Object.keys(riesgo.datos).length > 0"
                    class="mt-1 whitespace-pre-wrap font-mono text-xs text-texto-3"
                  >{{ JSON.stringify(riesgo.datos, null, 2) }}</pre>
                </td>
                <td class="px-2 py-1.5 align-top">
                  <InsigniaEstado
                    v-if="riesgo.confianza !== ''"
                    :texto="etiquetaConfianza(riesgo.confianza)"
                    :tono="tonoDeConfianza(riesgo.confianza)"
                  />
                </td>
                <td class="px-2 py-1.5 align-top text-texto-2">
                  Pages {{ riesgo.evidencia.paginas.join(', ') }}
                  <p
                    v-if="riesgo.evidencia.cita !== ''"
                    class="mt-1 text-xs text-texto-3"
                  >
                    {{ riesgo.evidencia.cita }}
                  </p>
                </td>
              </tr>
            </tbody>
          </table>

          <h2 class="mt-4 text-base font-semibold text-texto">
            Block details
          </h2>

          <EstadoVacio
            v-if="!cargandoBloques && errorBloques === null && bloques.length === 0"
            titulo="Analysis has no blocks"
            texto="There is no source data to display for this document."
          />

          <Cargando v-else-if="cargandoBloques" />
          <AvisoEnLinea
            v-else-if="errorBloques !== null"
            :mensaje="errorBloques"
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
                    class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
                  >
                    <span class="text-xs uppercase tracking-wide text-texto-3">
                      Block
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
                      Summary and extracted data
                    </span>
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="bloque in bloques"
                  :key="bloque.indice"
                  class="border-b border-borde"
                >
                  <th
                    scope="row"
                    class="px-2 py-1.5 text-left font-normal font-mono text-xs text-texto-2"
                  >
                    {{ bloque.indice }}
                  </th>
                  <td class="px-2 py-1.5 font-mono text-xs text-texto-2">
                    {{ bloque.paginas }}
                  </td>
                  <td class="px-2 py-1.5 text-texto-2">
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
              <Boton
                id="pagina-bloques-anterior"
                variante="secundario"
                :deshabilitado="paginaBloques <= 1"
                @click="cambiarPaginaBloques(-1)"
              >
                Previous
              </Boton>
              <span class="text-xs text-texto-3">Page {{ paginaBloques }} of {{ totalPaginasBloques }} · {{ totalBloques }} blocks</span>
              <Boton
                id="pagina-bloques-siguiente"
                variante="secundario"
                :deshabilitado="paginaBloques >= totalPaginasBloques"
                @click="cambiarPaginaBloques(1)"
              >
                Next
              </Boton>
            </nav>
          </div>
        </template>
      </Panel>
    </template>
  </div>
</template>
