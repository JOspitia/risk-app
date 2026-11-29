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
 * pantalla que dispara el pipeline en el navegador.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { cliente, ErrorApi, errorDeLaRespuesta } from '@/api/cliente'
import AvisoEnLinea from '@/components/AvisoEnLinea.vue'
import BarraProgreso from '@/components/BarraProgreso.vue'
import Boton from '@/components/Boton.vue'
import Cargando from '@/components/Cargando.vue'
import EstadoVacio from '@/components/EstadoVacio.vue'
import InsigniaEstado from '@/components/InsigniaEstado.vue'
import Panel from '@/components/Panel.vue'
import { encolarDocumento } from '@/services/colaAnalisis'
import { usePermisosStore } from '@/stores/permisos'

/**
 * El documento: lo que el detalle muestra del archivo y de su estado.
 *
 * El DTO del backend no expone la ruta del bucket (CA-14), y esta pantalla
 * no la busca.
 */
type Documento = {
  id: string
  nombre_archivo: string
  estado: string
  total_paginas: number | null
  tamano_bytes: number | null
  error_mensaje: string | null
  creado_en: string | null
  archivado_en: string | null
}

/** El avance del trabajo que analiza el documento (CA-10). */
type Avance = {
  estado: string
  progreso: number
  paso_actual: string | null
  duracion_ms: number | null
}

/**
 * Un riesgo del analisis.
 *
 * Es el envoltorio de `docs/CONTRATO-RESULTADO-ANALISIS.md`: lo nuestro
 * (clave, titulo, descripcion, evidencia y confianza) y lo de la plantilla
 * (datos).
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
  resumen_ejecutivo: string | null
  riesgos: Riesgo[]
  resumenes: ResumenBloque[]
  plantilla_version: number | null
}

/** Cuantos trabajos se miran para encontrar el de este documento. */
const LIMITE_DE_TRABAJOS = 50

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

/** El avance del trabajo, si el documento esta en proceso (CA-10). */
const avance = ref<Avance | null>(null)

/** Se esta generando el enlace de descarga. */
const descargando = ref(false)
/** El mensaje de la API, si la descarga fallo. */
const errorDescarga = ref<string | null>(null)
/** El aviso de la ultima descarga. */
const avisoDescarga = ref<string | null>(null)

/** El documento que se muestra: lo dice la ruta. */
const documentoId = computed(() => {
  const valor = route.params['id']
  if (Array.isArray(valor)) return valor[0] ?? ''
  return valor ?? ''
})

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

/** Carga el documento, su analisis y su avance. */
async function cargar(): Promise<void> {
  await cargarElDocumento()
  await cargarElAnalisis()
  await cargarElAvance()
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
      'No se pudo consultar el documento. Revise la conexion e intentelo de nuevo.',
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
    analisis.value = respuesta.data?.data ?? null
  } catch (fallo) {
    analisis.value = null
    errorAnalisis.value = mensajeDe(
      fallo,
      'No se pudo consultar el analisis. Revise la conexion e intentelo de nuevo.',
    )
  } finally {
    cargandoAnalisis.value = false
  }
}

/**
 * Pide el avance del documento que esta en proceso (CA-10).
 *
 * El avance vive en el trabajo (HU-08). Un documento puede tener varios
 * trabajos: el backend los ordena, y el primero de ese documento es el
 * ultimo que se abrio.
 */
async function cargarElAvance(): Promise<void> {
  avance.value = null
  const estado = documento.value?.estado
  if (estado !== 'en_proceso' && estado !== 'interrumpido') {
    return
  }
  try {
    const respuesta = await cliente.GET('/api/v1/trabajos', {
      params: { query: { limite: LIMITE_DE_TRABAJOS } },
    })
    if (!respuesta.response.ok) {
      return
    }
    const trabajos = respuesta.data?.data ?? []
    const trabajo = trabajos.find((otro) => otro.documento_id === documentoId.value)
    if (trabajo === undefined) {
      return
    }
    avance.value = {
      estado: trabajo.estado,
      progreso: trabajo.progreso,
      paso_actual: trabajo.paso_actual,
      duracion_ms: trabajo.duracion_ms,
    }
  } catch {
    // El avance es un extra: si no se puede consultar, el documento se ve
    // igual.
  }
}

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
      errorDescarga.value = 'No se pudo generar el enlace de descarga.'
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
          'No se pudo generar el enlace de descarga. Revise la conexion e intentelo de nuevo.',
        )
        return
      }
    }
    errorDescarga.value = mensajeDe(
      fallo,
      'No se pudo generar el enlace de descarga. Revise la conexion e intentelo de nuevo.',
    )
  } finally {
    descargando.value = false
  }
}

/** Lanza el analisis del documento (HU-07). */
function analizar(): void {
  void router.push({ name: 'documento-analisis', params: { id: documentoId.value } })
}

/** Encola el documento para el analisis local (HU-08). */
function encolarAnalisis(): void {
  const cola = encolarDocumento(documentoId.value)
  if (cola[0] === documentoId.value) analizar()
}

/** El texto que dice el estado de un documento. */
function textoDelEstado(estado: string): string {
  switch (estado) {
    case 'en_proceso':
      return 'En proceso'
    case 'completado':
      return 'Completado'
    case 'error':
      return 'Error'
    case 'interrumpido':
      return 'Interrumpido'
    case 'en_cola':
      return 'En cola'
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
  if (confianza === 'alta') return 'exito'
  if (confianza === 'media') return 'alerta'
  return 'neutro'
}

/** La fecha de un dato con marca de tiempo. */
function fechaDe(iso: string | null): string {
  if (iso === null || iso === '') return '—'
  const fecha = new Date(iso)
  if (Number.isNaN(fecha.getTime())) return '—'
  return fecha.toLocaleString('es-CO', { dateStyle: 'medium', timeStyle: 'short' })
}

/** El tamano del archivo, en la unidad que lo deja legible. */
function tamanoDe(bytes: number | null): string {
  if (bytes === null) return '—'
  const numero = new Intl.NumberFormat('es-CO', {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  })
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${numero.format(bytes / 1024)} KB`
  return `${numero.format(bytes / (1024 * 1024))} MB`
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

/**
 * El mensaje de la pantalla sin analisis.
 *
 * Depende del estado del documento: un documento en proceso va a tener
 * analisis, y uno en error no lo va a tener nunca.
 */
const mensajeSinAnalisis = computed(() => {
  const estado = documento.value?.estado
  if (estado === 'en_proceso') {
    return 'El documento esta en proceso. El resumen ejecutivo y los riesgos apareceran aqui cuando el analisis termine.'
  }
  if (estado === 'error') {
    return 'El documento termino en error: no hay analisis que consultar.'
  }
  return 'Todavia no hay un analisis para este documento.'
})

/** El titulo de la seccion del resultado. */
const tituloDelResultado = computed(() =>
  analisisAusente.value ? 'Todavia no hay analisis' : 'Resultado del analisis',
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
          El estado del analisis y sus resultados.
        </p>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <Boton
          v-if="puedeDescargar"
          id="descargar-documento"
          variante="secundario"
          :deshabilitado="descargando"
          @click="descargar"
        >
          {{ descargando ? 'Preparando...' : 'Descargar original' }}
        </Boton>
        <Boton
          v-if="puedeAnalizar"
          id="analizar-desde-detalle"
          variante="primario"
          @click="analizar"
        >
          Analizar documento
        </Boton>
        <Boton
          v-if="puedeAnalizar"
          id="encolar-analisis"
          variante="secundario"
          @click="encolarAnalisis"
        >
          Encolar analisis
        </Boton>
      </div>
    </header>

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
      <Panel titulo="Documento">
        <dl class="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <dt class="text-xs uppercase tracking-wide text-texto-3">
              Estado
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
              Paginas
            </dt>
            <dd class="mt-1 text-sm text-texto-2">
              {{ documento?.total_paginas ?? '—' }}
            </dd>
          </div>
          <div>
            <dt class="text-xs uppercase tracking-wide text-texto-3">
              Tamano
            </dt>
            <dd class="mt-1 text-sm text-texto-2">
              {{ tamanoDe(documento?.tamano_bytes ?? null) }}
            </dd>
          </div>
          <div>
            <dt class="text-xs uppercase tracking-wide text-texto-3">
              Cargado
            </dt>
            <dd class="mt-1 text-sm text-texto-2">
              {{ fechaDe(documento?.creado_en ?? null) }}
            </dd>
          </div>
        </dl>

        <AvisoEnLinea
          v-if="documento?.estado === 'error' && documento.error_mensaje !== null"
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
        titulo="Avance"
      >
        <BarraProgreso
          :porcentaje="avance.progreso"
          etiqueta="Avance del analisis"
        />
        <p
          class="mt-2 text-sm text-texto-2"
          role="status"
        >
          {{ avance.paso_actual ?? 'Esperando el siguiente paso' }}
        </p>
        <p class="mt-1 text-xs text-texto-3">
          {{ textoDelEstado(avance.estado) }} · Duracion: {{ duracionDe(avance.duracion_ms) }}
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
            Resumen ejecutivo
          </h2>
          <p class="mt-1 text-sm text-texto-2">
            {{ analisis.resumen_ejecutivo ?? 'Sin resumen ejecutivo' }}
          </p>

          <h2 class="mt-4 text-base font-semibold text-texto">
            Riesgos
          </h2>

          <EstadoVacio
            v-if="analisis.riesgos.length === 0"
            titulo="No se encontraron riesgos"
            texto="El modelo no encontro riesgos en este documento. Eso no significa que el documento no tenga ninguno."
          />

          <table
            v-else
            class="w-full border-collapse text-sm"
          >
            <caption class="sr-only">
              Riesgos encontrados, con su confianza y las paginas de evidencia
            </caption>
            <thead>
              <tr>
                <th
                  scope="col"
                  class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
                >
                  <span class="text-xs uppercase tracking-wide text-texto-3">
                    Riesgo
                  </span>
                </th>
                <th
                  scope="col"
                  class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
                >
                  <span class="text-xs uppercase tracking-wide text-texto-3">
                    Confianza
                  </span>
                </th>
                <th
                  scope="col"
                  class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
                >
                  <span class="text-xs uppercase tracking-wide text-texto-3">
                    Evidencia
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
                </td>
                <td class="px-2 py-1.5 align-top">
                  <InsigniaEstado
                    :texto="riesgo.confianza"
                    :tono="tonoDeConfianza(riesgo.confianza)"
                  />
                </td>
                <td class="px-2 py-1.5 align-top text-texto-2">
                  Paginas {{ riesgo.evidencia.paginas.join(', ') }}
                </td>
              </tr>
            </tbody>
          </table>

          <h2 class="mt-4 text-base font-semibold text-texto">
            Resumenes por bloque
          </h2>

          <EstadoVacio
            v-if="analisis.resumenes.length === 0"
            titulo="El analisis no tiene bloques"
            texto="Un documento sin bloques no tiene resumenes que mostrar."
          />

          <div
            v-else
            class="mt-2 max-h-96 overflow-y-auto"
          >
            <table class="w-full border-collapse text-sm">
              <caption class="sr-only">
                Resumen de cada bloque del analisis, con su rango de paginas
              </caption>
              <thead>
                <tr>
                  <th
                    scope="col"
                    class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
                  >
                    <span class="text-xs uppercase tracking-wide text-texto-3">
                      Bloque
                    </span>
                  </th>
                  <th
       
                    scope="col"
                    class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
                  >
                    <span class="text-xs uppercase tracking-wide text-texto-3">
                      Paginas
                    </span>
                  </th>
                  <th
                    scope="col"
                    class="border-b border-borde bg-superficie-2 px-2 py-1.5 text-left"
                  >
                    <span class="text-xs uppercase tracking-wide text-texto-3">
                      Resumen
                    </span>
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="resumen in analisis.resumenes"
                  :key="resumen.indice"
                  class="border-b border-borde"
                >
                  <th
                    scope="row"
                    class="px-2 py-1.5 text-left font-normal font-mono text-xs text-texto-2"
                  >
                    {{ resumen.indice }}
                  </th>
                  <td class="px-2 py-1.5 font-mono text-xs text-texto-2">
                    {{ resumen.paginas }}
                  </td>
                  <td class="px-2 py-1.5 text-texto-2">
                    {{ resumen.resumen }}
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
      </Panel>
    </template>
  </div>
</template>
