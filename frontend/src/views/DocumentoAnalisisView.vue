<script setup lang="ts">
/**
 * El analisis del documento (HU-07) y el reanálisis con la plantilla vigente
 * (HU-10).
 *
 * Esta pantalla es la que **dispara** el pipeline del navegador y muestra su
 * avance. El pipeline en si (ETL, Map-Reduce) vive en `services/`; aqui lo
 * que hay es el flujo de la persona:
 *
 * 1. La plantilla activa: la instruccion y el esquema los decide el
 *    servidor, el cliente no los inventa (SP-08).
 * 2. El modelo, que tiene que estar en el equipo (HU-05). Si no esta, la
 *    pantalla lo dice y ofrece descargarlo.
 * 3. El PDF, que se lee **en este equipo**: se pide la URL firmada y se
 *    descarga del almacenamiento privado. Los bytes **no** pasan por la API
 *    (CA-10).
 * 4. El pipeline local y su avance persistido en el trabajo de HU-08.
 * 5. El envio del resultado, que es la **unica** peticion con contenido.
 * 6. El resultado: el resumen ejecutivo y los riesgos con su evidencia.
 *
 * El tamano de bloque **no se escribe**: sale de la ventana de contexto del
 * modelo que hay en la configuracion (CA-03).
 *
 * El seguimiento es persistido por la API; el PDF y el texto permanecen en
 * el navegador.
 *
 * **La pantalla tiene dos modos**, segun la ruta: el analisis (HU-07) y el
 * reanálisis (HU-10). El flujo es el mismo —plantilla, PDF, pipeline,
 * progreso y envio del resultado—; lo que cambia es como se abre el trabajo
 * y que se comprueba antes de arrancar. El reanálisis, ademas, **no pide el
 * archivo a la persona**: el PDF se descarga del almacenamiento privado por
 * URL firmada, como en el analisis (CA-01).
 */
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useRouter } from 'vue-router'

import { cliente, errorDeLaRespuesta } from '@/api/cliente'
import AvisoEnLinea from '@/components/AvisoEnLinea.vue'
import BarraProgreso from '@/components/BarraProgreso.vue'
import Boton from '@/components/Boton.vue'
import CampoSeleccion from '@/components/CampoSeleccion.vue'
import DialogoDescargaModelo from '@/components/DialogoDescargaModelo.vue'
import EstadoVacio from '@/components/EstadoVacio.vue'
import InsigniaEstado from '@/components/InsigniaEstado.vue'
import Panel from '@/components/Panel.vue'
import { etiquetaConfianza } from '@/shared/confianza'
import { crearMotorAnalisisWebllm } from '@/services/motorAnalisisWebllm'
import { crearMotorAnalisisDeepseek } from '@/services/motorAnalisisDeepseek'
import { bytesDeModelo, modeloEnCache } from '@/services/motorNavegador'
import {
  analizarPaginas,
  calcularTokensDisponiblesEntradaMap,
  contarBloquesDeInferencia,
  type MotorAnalisis,
  type PlantillaAnalisis,
  type ProgresoAnalisis,
  type ResultadoAnalisis,
} from '@/services/pipelineAnalisis'
import { extraerPaginasPdf } from '@/services/pipelinePdf'
import { limpiarTextoPagina } from '@/services/pipelineTexto'
import {
  evaluarReanalisis,
  leerComparacion,
  type ComparacionAnalisis,
  type EstadoReanalisis,
} from '@/services/reanalisis'
import { paginasPorBloque } from '@/services/tamanoBloque'
import { listarPlantillas, type Plantilla } from '@/services/plantillas'
import { completarDocumentoEnCola, siguienteDocumentoEnCola } from '@/services/colaAnalisis'
import { useCapacidadStore } from '@/stores/capacidad'
import { useDescargasStore } from '@/stores/descargas'
import { useMotorStore } from '@/stores/motor'

const route = useRoute()
const router = useRouter()
const motor = useMotorStore()
const descargas = useDescargasStore()
const capacidad = useCapacidadStore()

/** La fase de la pantalla: lo que puede hacer la persona ahora mismo. */
type Fase = 'preparando' | 'listo' | 'analizando' | 'enviando' | 'terminado'

const fase = ref<Fase>('preparando')
/** El modo de la pantalla: el analisis (HU-07) o el reanálisis (HU-10). */
const esReanalisis = computed(() => route.name === 'documento-reanalisis')
/** La plantilla activa: la instruccion y el esquema del analisis. */
const plantilla = ref<PlantillaAnalisis | null>(null)
const plantillasDisponibles = ref<Plantilla[]>([])
const plantillaSeleccionadaId = ref('')
/** El mensaje de la ultima falla. Vive en la pantalla: un error no es un toast. */
const error = ref<string | null>(null)
const mensajeExito = ref<string | null>(null)
/** El tono del aviso: un fallo de envio es una alerta, no un error. */
const tonoError = ref<'error' | 'alerta'>('error')
/** El ultimo avance que reporto el pipeline. */
const progreso = ref<ProgresoAnalisis | null>(null)
/** El porcentaje que se ve: nunca baja (CA-09). */
const porcentaje = ref(0)
const trabajoId = ref<string | null>(null)
const tiempoTranscurrido = ref('00:00')
const estadoTrabajo = ref<string | null>(null)
const actividadesTrabajo = ref<Array<{
  id_reporte: string
  tipo: string
  mensaje: string | null
  pagina_inicio: number | null
  pagina_fin: number | null
  duracion_ms: number | null
  creado_en: string
}>>([])
let temporizadorTrabajo: ReturnType<typeof setInterval> | null = null
let temporizadorRedireccion: ReturnType<typeof setTimeout> | null = null
let colaDeReportes: Promise<void> = Promise.resolve()
/** El resultado del analisis, cuando termino. */
const resultado = ref<ResultadoAnalisis | null>(null)
/**
 * La comparacion con el analisis anterior, cuando la API la devuelve.
 *
 * Es **informativa**: avisa, no bloquea y no revierte (S8). Sin comparacion
 * (el primer analisis del documento) no se muestra nada.
 */
const comparacion = ref<ComparacionAnalisis | null>(null)
/** El analisis termino, pero el resultado no se pudo enviar (SP-09). */
const envioPendiente = ref(false)
/** El modelo esta en el equipo: `null` mientras no se comprueba. */
const modeloListo = ref<boolean | null>(null)
/** El dialogo de descarga del modelo esta abierto. */
const dialogoModelo = ref(false)
/** Cuantos bloques salen del documento, para decirlos antes de empezar. */
const totalDeBloques = ref(0)
/** Eventos sanitizados: nunca incluyen el prompt ni la salida del modelo. */
const eventosConsola = ref<string[]>(['Console ready. Document content is not displayed here.'])
const inferenciaEnCurso = ref(false)
const segundosInferencia = ref(0)
let temporizadorInferencia: ReturnType<typeof setInterval> | null = null

const estadoInferencia = computed(() => {
  if (!inferenciaEnCurso.value) return null
  const minutos = String(Math.floor(segundosInferencia.value / 60)).padStart(2, '0')
  const segundos = String(segundosInferencia.value % 60).padStart(2, '0')
  return `Inference in progress: ${minutos}:${segundos}; no response from the model yet. This timer measures waiting time, not generated tokens. Each request is limited to 2 minutes.`
})

function registrarEventoConsola(mensaje: string): void {
  const hora = new Date().toLocaleTimeString('en-US', { hour12: false })
  eventosConsola.value = [...eventosConsola.value, `[${hora}] ${mensaje}`].slice(-30)
}

/** El documento que se analiza: lo dice la ruta. */
const documentoId = computed(() => {
  const valor = route.params['id']
  if (Array.isArray(valor)) return valor[0] ?? ''
  return valor ?? ''
})

/** La configuracion del motor: de aqui salen el modelo y el tamano de bloque. */
const configuracion = computed(() => motor.configuracion)

/** El modelo elegido, en el catalogo. */
const modeloEnCatalogo = computed(
  () => motor.modelos.find((unModelo) => unModelo.clave === configuracion.value?.modelo) ?? null,
)
const usaProveedorExterno = computed(() => modeloEnCatalogo.value?.proveedor === 'deepseek')

/** Los bytes que ocupa el modelo en el equipo. */
const bytesDelModelo = computed(() => bytesDeModelo(modeloEnCatalogo.value?.vram_estimada_mb ?? 0))

/** El estado del modelo en este equipo. */
const estadoDelModelo = computed(() =>
  configuracion.value === null ? null : descargas.estadoDe(configuracion.value.modelo),
)

/** Las paginas por bloque: las deriva la ventana de contexto (CA-03). */
const paginasPorBloqueDelModelo = computed(() =>
  configuracion.value === null ? 0 : paginasPorBloque(configuracion.value.ventana_contexto),
)

/** Se puede analizar: hay plantilla y el modelo elegido está disponible. */
const puedeAnalizar = computed(
  () => fase.value === 'listo' && plantilla.value !== null
    && (usaProveedorExterno.value || modeloListo.value === true),
)

/** Lo que esta haciendo el pipeline ahora mismo. */
const descripcionProgreso = computed(() => {
  if (estadoInferencia.value !== null) return estadoInferencia.value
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
function mensajeDe(fallo: unknown, porDefecto: string): string {
  return fallo instanceof Error ? fallo.message : porDefecto
}

onMounted(() => {
  void preparar()
})

watch(documentoId, (nuevo, anterior) => {
  if (nuevo !== anterior) void preparar()
})

onUnmounted(() => {
  detenerTemporizadorInferencia()
  detenerPollingTrabajo()
  if (temporizadorRedireccion !== null) clearTimeout(temporizadorRedireccion)
})

/**
 * Prepara el analisis: configuracion, plantilla y modelo.
 *
 * El PDF **no** se pide aqui: se pide cuando el analisis empieza, para que
 * el documento no se descargue del almacenamiento si al final no se analiza.
 *
 * En el modo reanálisis se comprueba antes que el documento se pueda
 * reanalizar (S5): si no se puede, el motivo se muestra en pantalla y el
 * flujo termina, sin abrir trabajo y sin descargar el PDF.
 */
async function preparar(): Promise<void> {
  fase.value = 'preparando'
  error.value = null
  try {
    await motor.cargar()
    if (motor.configuracion === null) {
      throw new Error(
        'Could not load model configuration. Check your connection and try again.',
      )
    }
    await capacidad.detectar()
    const plantillasVisibles = await listarPlantillas()
    const plantillasOrganizacion = plantillasVisibles.filter((opcion) => !opcion.es_del_sistema)
    const grupoDisponible = plantillasOrganizacion.length > 0
      ? plantillasOrganizacion
      : plantillasVisibles.filter((opcion) => opcion.es_del_sistema)
    plantillasDisponibles.value = grupoDisponible.filter((opcion) => opcion.activa)
    if (esReanalisis.value) {
      plantilla.value = await pedirLaPlantilla()
      plantillaSeleccionadaId.value = plantilla.value.plantillaId
    } else {
      const predeterminada =
        plantillasDisponibles.value.find((opcion) => opcion.activa && !opcion.es_del_sistema) ??
        plantillasDisponibles.value.find((opcion) => opcion.activa) ??
        plantillasDisponibles.value[0]
      if (predeterminada === undefined) {
        throw new Error('No active template versions are available for analysis.')
      }
      seleccionarPlantilla(predeterminada.plantilla_id)
    }
    modeloListo.value = modeloEnCatalogo.value?.proveedor === 'deepseek'
      ? true
      : await modeloEnCache(motor.configuracion.modelo)
    if (esReanalisis.value) {
      const estado = await pedirElEstadoDeReanalisis()
      if (!estado.sePuede) {
        // Sin reanálisis no hay trabajo ni PDF: el motivo se queda en la
        // pantalla y el flujo termina aqui.
        tonoError.value = 'alerta'
        error.value = estado.mensaje ?? 'This document cannot be reanalyzed.'
        return
      }
    }
    fase.value = 'listo'
    if (!esReanalisis.value && siguienteDocumentoEnCola() === documentoId.value) void analizar()
  } catch (fallo) {
    tonoError.value = 'error'
    error.value = mensajeDe(fallo, 'Could not prepare document analysis.')
  }
}

/** La eleccion del analisis es local al documento; no activa la plantilla global. */
function seleccionarPlantilla(plantillaId: string): void {
  plantillaSeleccionadaId.value = plantillaId
  const seleccionada = plantillasDisponibles.value.find(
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

const textoPlantillaSeleccionada = computed(() => {
  const seleccionada = plantillasDisponibles.value.find(
    (opcion) => opcion.plantilla_id === plantilla.value?.plantillaId,
  )
  return seleccionada === undefined
    ? (plantilla.value?.plantillaId ?? 'No template selected')
    : `${seleccionada.nombre} · v${seleccionada.version}`
})

const opcionesPlantilla = computed(() =>
  plantillasDisponibles.value.map((opcion) => ({
    valor: opcion.plantilla_id,
    texto: `${opcion.nombre} · v${opcion.version}${opcion.activa ? ' · activa' : ''}`,
  })),
)

/**
 * El estado del reanálisis: si se puede y por que no.
 *
 * Es una consulta de solo lectura: la UI decide si ofrece la accion (CA-04)
 * sin depender de la consulta de resultados.
 */
async function pedirElEstadoDeReanalisis(): Promise<EstadoReanalisis> {
  const respuesta = await cliente.GET('/api/v1/documentos/{documento_id}/reanalisis', {
    params: { path: { documento_id: documentoId.value } },
  })
  if (!respuesta.response.ok) {
    throw errorDeLaRespuesta(respuesta.error, respuesta.response.status)
  }
  return evaluarReanalisis(respuesta.data?.data)
}

/** La plantilla activa: la instruccion y el esquema los decide el servidor. */
async function pedirLaPlantilla(): Promise<PlantillaAnalisis> {
  const respuesta = await cliente.GET('/api/v1/plantillas/activa')
  if (!respuesta.response.ok) {
    throw errorDeLaRespuesta(respuesta.error, respuesta.response.status)
  }
  const datos = respuesta.data?.data
  if (datos === null || datos === undefined) {
    throw new Error('The API did not return the active template.')
  }
  return {
    plantillaId: datos.plantilla_id,
    version: datos.version,
    instruccion: datos.instruccion,
    esquema: datos.esquema,
  }
}

/**
 * El PDF, en este equipo.
 *
 * Se pide la URL firmada y se descarga del almacenamiento privado: los
 * bytes **no** van a la API (CA-10). La peticion con contenido del documento
 * es la del resultado ya procesado.
 */
async function pedirElPdf(): Promise<File> {
  const respuesta = await cliente.GET('/api/v1/documentos/{documento_id}/descarga', {
    params: { path: { documento_id: documentoId.value } },
  })
  if (!respuesta.response.ok) {
    throw errorDeLaRespuesta(respuesta.error, respuesta.response.status)
  }
  const datos = respuesta.data?.data
  if (datos === null || datos === undefined) {
    throw new Error('The API did not return a document download URL.')
  }
  const descarga = await fetch(datos.url_firmada)
  if (!descarga.ok) {
    throw new Error('Could not download the PDF from private storage.')
  }
  const bytes = await descarga.blob()
  return new File([bytes], 'documento.pdf', { type: 'application/pdf' })
}

/**
 * Abre el trabajo del analisis o del reanálisis.
 *
 * El reanálisis **no** usa `POST /api/v1/trabajos`: tiene su propio endpoint,
 * que comprueba las precondiciones del documento (archivado, sin trabajo
 * vivo, con analisis anterior y con la plantilla vigente distinta) y abre un
 * trabajo de tipo `reanalisis` (ADR-48). El trabajo del analisis anterior no
 * se toca.
 */
async function abrirElTrabajo(): Promise<{ id: string; estado: string }> {
  if (esReanalisis.value) {
    const apertura = await cliente.POST('/api/v1/documentos/{documento_id}/reanalisis', {
      params: { path: { documento_id: documentoId.value } },
    })
    if (!apertura.response.ok) {
      throw errorDeLaRespuesta(apertura.error, apertura.response.status)
    }
    const datos = apertura.data?.data
    if (datos === null || datos === undefined) {
      throw new Error('The API did not return the reanalysis job.')
    }
    return { id: datos.trabajo_id, estado: 'en_cola' }
  }
  const apertura = await cliente.POST('/api/v1/trabajos', {
    body: { documento_id: documentoId.value },
  })
  if (!apertura.response.ok) {
    throw errorDeLaRespuesta(apertura.error, apertura.response.status)
  }
  const trabajo = apertura.data?.data
  if (trabajo === null || trabajo === undefined) {
    throw new Error('The API did not return the job.')
  }
  return { id: trabajo.id, estado: trabajo.estado }
}

/**
 * Corre el pipeline y envia el resultado.
 *
 * El orden es el de la HU: el PDF, el texto, los bloques, el mapa y el
 * reduce, y al final el envio.
 */
async function analizar(): Promise<void> {
  if (!puedeAnalizar.value) return
  const config = motor.configuracion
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

  // Los motores locales deben estar descargados. Un proveedor remoto no ocupa
  // espacio en el dispositivo y no se valida contra Cache API.
  const modeloConfigurado = motor.modelos.find((item) => item.clave === config.modelo)
  if (modeloConfigurado?.proveedor !== 'deepseek' && !(await modeloEnCache(config.modelo))) {
    modeloListo.value = false
    fase.value = 'listo'
    tonoError.value = 'alerta'
    error.value =
      'The model is not on this device. Download it to analyze this document; it only needs to be downloaded once.'
    dialogoModelo.value = true
    return
  }

  try {
    const trabajo = await abrirElTrabajo()
    trabajoId.value = trabajo.id
    estadoTrabajo.value = trabajo.estado
    await reportarTrabajo(0, 'Analysis started', 'extraccion', 'Analysis queued.')
    iniciarPollingTrabajo()
  } catch (fallo) {
    tonoError.value = 'error'
    error.value = mensajeDe(fallo, 'Could not start analysis tracking.')
    fase.value = 'listo'
    return
  }

  let motorDelNavegador: { motor: MotorAnalisis; cerrar: () => void } | null = null
  try {
    // 1. El PDF, en este equipo.
    registrarEventoConsola('Requesting the PDF from private storage.')
    const archivo = await pedirElPdf()
    registrarEventoConsola('PDF downloaded to this device.')
    // 2. El texto, pagina a pagina.
    const paginas = await extraerPaginasPdf(archivo)
    const texto = paginas.map(limpiarTextoPagina)
    registrarEventoConsola(`Text extracted locally: ${paginas.length} pages.`)
    await reportarTrabajo(5, 'Extracting text', 'extraccion', 'Text extracted locally.')
    // 3. Los bloques, con el tamano derivado de la ventana del modelo.
    const bloquesPorBloque = paginasPorBloque(config.ventana_contexto)
    const tokensDisponiblesEntrada = calcularTokensDisponiblesEntradaMap(
      config.ventana_contexto,
      plantillaActiva,
    )
    totalDeBloques.value = contarBloquesDeInferencia(
      texto,
      bloquesPorBloque,
      config.overlap_paginas,
      tokensDisponiblesEntrada,
    )
    registrarEventoConsola(`Planned inference requests: ${totalDeBloques.value}.`)
    // 4. El mapa y el reduce, con el motor del navegador.
    motorDelNavegador = modeloConfigurado?.proveedor === 'deepseek'
      ? crearMotorAnalisisDeepseek()
      : await crearMotorAnalisisWebllm(config.modelo)
    registrarEventoConsola(modeloConfigurado?.proveedor === 'deepseek'
      ? 'Warning: document text is being sent to DeepSeek for cloud inference.'
      : 'Local model ready. Inference started; generating and validating JSON.')
    iniciarTemporizadorInferencia()
    const salida = await analizarPaginas(texto, {
      plantilla: plantillaActiva,
      paginasPorBloque: bloquesPorBloque,
      solapamiento: config.overlap_paginas,
      tokensDisponiblesEntrada,
      temperatura: config.temperatura,
      motor: motorDelNavegador.motor,
      alProgresar: registrarProgreso,
    })
    resultado.value = salida
    registrarEventoConsola('Inference completed and output validated.')
    // 5. El envio: la unica peticion con contenido del documento.
    fase.value = 'enviando'
    registrarEventoConsola('Sending only the processed result to the server.')
    await enviarElResultado(salida)
    await esperarReportes()
    envioPendiente.value = false
    fase.value = 'terminado'
    registrarEventoConsola(
      esReanalisis.value
        ? 'Reanalysis completed and results saved.'
        : 'Analysis completed and results saved.',
    )
    const esCabezaDeCola =
      !esReanalisis.value && siguienteDocumentoEnCola() === documentoId.value
    const siguiente = esCabezaDeCola
      ? completarDocumentoEnCola(documentoId.value)
      : null
    if (siguiente !== null) {
      await router.push({ name: 'documento-analisis', params: { id: siguiente } })
    } else {
      mensajeExito.value = esReanalisis.value
        ? 'Reanalysis completed and saved successfully. Returning to reports...'
        : 'Analysis completed and saved successfully. Returning to reports...'
      temporizadorRedireccion = setTimeout(() => {
        void router.push({ name: 'documentos' })
      }, 1200)
    }
  } catch (fallo) {
    // Un fallo de envio no es un fallo de analisis: el resultado local esta
    // y lo que falta es mandarlo (SP-09).
    if (resultado.value !== null) {
      envioPendiente.value = true
      tonoError.value = 'alerta'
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
      error.value = mensajeDe(fallo, 'Could not complete document analysis.')
      registrarEventoConsola('Analysis stopped. See the error details above.')
    }
    fase.value = resultado.value === null ? 'listo' : 'terminado'
  } finally {
    detenerTemporizadorInferencia()
    // El motor se cierra siempre: si no, el Web Worker queda vivo en el
    // equipo y la proxima analyze no puede empezar.
    motorDelNavegador?.cerrar()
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
function registrarProgreso(evento: ProgresoAnalisis): void {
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
  const mensaje = evento.etapa === 'bloque'
     ? `Block ${evento.completados} of ${evento.total} completed.`
     : `Consolidation ${evento.completados} of ${evento.total}.`
  colaDeReportes = colaDeReportes.then(() => reportarTrabajo(
    porcentaje.value,
    descripcionProgreso.value,
    tipo,
    mensaje,
    'en_proceso',
    undefined,
    evento.paginaInicio,
    evento.paginaFin,
  ))
}

async function reportarTrabajo(
  avance: number,
  paso: string,
  tipo: 'extraccion' | 'bloque' | 'reduce' | 'persistencia',
  mensaje: string,
  estado: 'en_proceso' | 'error' = 'en_proceso',
  errorMensaje?: string,
  paginaInicio?: number,
  paginaFin?: number,
): Promise<void> {
  const id = trabajoId.value
  if (id === null) return
  const actividad = {
    id_reporte: crypto.randomUUID(),
    tipo,
    mensaje,
    ...(paginaInicio === undefined ? {} : { pagina_inicio: paginaInicio }),
    ...(paginaFin === undefined ? {} : { pagina_fin: paginaFin }),
  }
  for (let intento = 0; intento < 3; intento += 1) {
    try {
      const respuesta = await cliente.POST('/api/v1/trabajos/{trabajo_id}/progreso', {
        params: { path: { trabajo_id: id } },
        body: {
          estado,
          progreso: avance,
          paso_actual: paso,
          error_mensaje: errorMensaje ?? null,
          actividades: [actividad],
        },
      })
      if (respuesta.response.ok) return
    } catch {
      // Se reintenta; el resultado del análisis no depende del canal de progreso.
    }
    if (intento < 2) await new Promise((resolver) => setTimeout(resolver, 250 * (intento + 1)))
  }
  // El guardado del resultado es la autoridad sobre el éxito del análisis.
  // Un reporte auxiliar fallido no debe convertir un análisis persistido en
  // un falso error de envío.
  registrarEventoConsola('Progress update could not be reported; analysis continues.')
}

async function esperarReportes(): Promise<void> {
  await colaDeReportes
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
    const respuesta = await cliente.GET('/api/v1/trabajos/{trabajo_id}', {
      params: { path: { trabajo_id: id } },
    })
    if (!respuesta.response.ok) return
    const trabajo = respuesta.data?.data
    if (trabajo === null || trabajo === undefined) return
    estadoTrabajo.value = trabajo.estado
    porcentaje.value = Math.max(porcentaje.value, trabajo.progreso)
    const segundos = Math.floor((trabajo.duracion_ms ?? 0) / 1000)
    tiempoTranscurrido.value = `${String(Math.floor(segundos / 60)).padStart(2, '0')}:${String(Math.max(0, segundos % 60)).padStart(2, '0')}`
    actividadesTrabajo.value = trabajo.actividades ?? []
    if (!['en_cola', 'en_proceso'].includes(trabajo.estado)) detenerPollingTrabajo()
  } catch {
    // El análisis sigue en el Worker; el siguiente ciclo vuelve a intentar la lectura.
  }
}

/**
 * Envia el resultado del analisis.
 *
 * Lo que se manda es el resultado ya procesado: el texto del documento no
 * viaja (CA-10). El backend lo valida todo otra vez (CA-05).
 */
async function enviarElResultado(salida: ResultadoAnalisis): Promise<void> {
  const respuesta = await cliente.POST('/api/v1/documentos/{documento_id}/analisis', {
    params: { path: { documento_id: documentoId.value } },
    body: {
      // El contrato del API es camelCase (lo define `RegistrarAnalisisRequest`).
      plantillaId: salida.plantillaId,
      plantillaVersion: salida.plantillaVersion,
      resumenEjecutivo: salida.resumenEjecutivo,
      riesgos: salida.riesgos,
      bloques: salida.bloques.map((bloque) => ({
        indice: bloque.indice,
        paginaInicio: bloque.paginaInicio,
        paginaFin: bloque.paginaFin,
        resumen: bloque.resumen,
        riesgos: bloque.riesgos,
      })),
    },
  })
  if (!respuesta.response.ok) {
    throw errorDeLaRespuesta(respuesta.error, respuesta.response.status)
  }
  // La comparacion con el analisis anterior la devuelve la API en el mismo
  // registro (ADR-49). Es **informativa**: no bloquea ni revierte.
  comparacion.value = leerComparacion(respuesta.data?.data)
}

/** Reintenta el envio del resultado, sin volver a analizar (SP-09). */
async function reenviarElResultado(): Promise<void> {
  if (resultado.value === null) return
  fase.value = 'enviando'
  error.value = null
  try {
    await enviarElResultado(resultado.value)
    envioPendiente.value = false
    fase.value = 'terminado'
  } catch {
    envioPendiente.value = true
    tonoError.value = 'alerta'
    error.value =
      'The result still cannot be sent. Check your connection and try again.'
    fase.value = 'terminado'
  }
}

/** Descarga el modelo en este equipo (HU-05). */
async function descargarElModelo(): Promise<void> {
  const config = motor.configuracion
  if (config === null || usaProveedorExterno.value) return
  await descargas.descargar(
    config.modelo,
    bytesDelModelo.value,
    undefined,
    capacidad.espacio?.libreMb,
  )
  modeloListo.value = await modeloEnCache(config.modelo)
  if (modeloListo.value) {
    dialogoModelo.value = false
    error.value = null
  }
}

/** El tono de la insignia de la confianza de un riesgo. */
function tonoDeConfianza(confianza: string): 'exito' | 'alerta' | 'neutro' {
  if (confianza === 'alta' || confianza === 'high') return 'exito'
  if (confianza === 'media' || confianza === 'medium') return 'alerta'
  return 'neutro'
}

/** El texto del boton principal: segun el modo y la fase de la pantalla. */
const textoDelBoton = computed(() => {
  const enCurso = fase.value === 'analizando' || fase.value === 'enviando'
  if (esReanalisis.value) return enCurso ? 'Reanalyzing...' : 'Reanalyze document'
  return enCurso ? 'Analyzing...' : 'Analyze document'
})

const estadoTrabajoVisible = computed(() => {
  const etiquetas: Record<string, string> = {
    en_cola: 'Queued',
    en_proceso: 'In progress',
    completado: 'Completed',
    error: 'Error',
    cancelado: 'Canceled',
    interrumpido: 'Interrupted',
  }
  return estadoTrabajo.value ? etiquetas[estadoTrabajo.value] ?? estadoTrabajo.value : 'Preparing'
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
    { titulo: 'Unchanged', riesgos: comparacionActual.persisten },
    { titulo: 'New', riesgos: comparacionActual.nuevos },
    { titulo: 'No longer detected', riesgos: comparacionActual.desaparecidos },
  ]
})

/** El aviso de la caida de hallazgos, vacio cuando no hay aviso. */
const avisoDeComparacion = computed(() => comparacion.value?.aviso ?? '')

/** La advertencia de plantillas distintas, vacia cuando no hay. */
const advertenciaDeComparacion = computed(
  () => comparacion.value?.advertencia_plantilla ?? '',
)
</script>

<template>
  <div class="space-y-6">
    <header class="border-b border-borde pb-4">
      <h1 class="text-xl font-semibold text-texto">
        {{ esReanalisis ? 'Reanalyze document' : 'Analyze document' }}
      </h1>
      <p class="mt-1 text-sm text-texto-3">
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

    <Panel :titulo="esReanalisis ? 'Reanalysis' : 'Setup'">
      <div class="space-y-4">
        <p class="text-sm text-texto-2">
          <template v-if="esReanalisis">
            Reanalysis processes the document again with the current template. It takes as long as an analysis.
          </template>
          <template v-else>
            <template v-if="usaProveedorExterno">
              The analysis runs on DeepSeek; no model download is needed. Progress is shown here.
            </template>
            <template v-else>
              A 100-page document takes minutes, not seconds. The model runs on this device, and progress is shown here.
            </template>
          </template>
        </p>

        <AvisoEnLinea
          v-if="usaProveedorExterno"
          mensaje="Privacy warning: text extracted from this document will be sent to DeepSeek, an external service. Use synthetic or non-confidential documents only."
          tono="alerta"
        />

        <AvisoEnLinea
          v-if="error !== null"
          :mensaje="error"
          :tono="tonoError"
        />

        <AvisoEnLinea
          v-if="mensajeExito !== null"
          :mensaje="mensajeExito"
          tono="exito"
        />

        <dl class="grid gap-2 border border-borde bg-superficie-2 p-3 text-sm sm:grid-cols-3">
          <div>
            <dt class="text-texto-3">
              Template
            </dt>
            <dd class="break-all text-texto">
              {{ textoPlantillaSeleccionada }}
            </dd>
          </div>
          <div>
            <dt class="text-texto-3">
              Model
            </dt>
            <dd class="text-texto">
              {{ modeloEnCatalogo?.nombre ?? configuracion?.modelo ?? 'Sin configurar' }}
            </dd>
          </div>
          <div>
            <dt class="text-texto-3">
              Chunk size
            </dt>
            <dd class="text-texto">
              {{ paginasPorBloqueDelModelo }} pages per chunk
            </dd>
          </div>
        </dl>

        <CampoSeleccion
          v-if="!esReanalisis"
          id="plantilla-analisis"
          v-model="plantillaSeleccionadaId"
          etiqueta="Template for this analysis"
          :opciones="opcionesPlantilla"
          :deshabilitado="fase !== 'listo' || opcionesPlantilla.length === 0"
          ayuda="Only active versions are shown. The selection applies to this analysis and does not change other templates."
          @update:model-value="seleccionarPlantilla"
        />

        <div class="flex flex-wrap items-center gap-2">
          <InsigniaEstado
            v-if="usaProveedorExterno"
            texto="Cloud model · no download required"
            tono="neutro"
          />
          <InsigniaEstado
            v-else-if="modeloListo === true"
            texto="Model available on this device"
            tono="exito"
          />
          <InsigniaEstado
            v-else-if="modeloListo === false"
            texto="Model not downloaded"
            tono="alerta"
          />

          <Boton
            :id="esReanalisis ? 'reanalizar-documento' : 'analizar-documento'"
            variante="primario"
            :deshabilitado="!puedeAnalizar"
            @click="analizar"
          >
            {{ textoDelBoton }}
          </Boton>

          <Boton
            v-if="modeloListo === false"
            id="descargar-modelo"
            variante="secundario"
            @click="dialogoModelo = true"
          >
            Download model
          </Boton>
        </div>

        <div class="mt-4 border border-borde bg-superficie p-3">
          <p class="text-xs font-semibold text-texto">
            Analysis console
          </p>
          <ol
            class="mt-2 max-h-48 space-y-1 overflow-y-auto font-mono text-xs text-texto-2"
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
            v-if="estadoInferencia !== null"
            class="mt-2 text-xs text-texto-2"
            role="status"
          >
            {{ estadoInferencia }}
          </p>
        </div>
      </div>
    </Panel>

    <Panel
      v-if="progreso !== null || trabajoId !== null"
      titulo="Progress"
    >
      <p
        class="mb-2 text-sm text-texto-2"
        role="status"
      >
        Status: {{ estadoTrabajoVisible }} · Elapsed time: {{ tiempoTranscurrido }}
      </p>
      <BarraProgreso
        :porcentaje="porcentaje"
        etiqueta="Analysis progress"
      />
      <p
        class="mt-2 text-sm text-texto-2"
        role="status"
      >
        {{ descripcionProgreso }}
      </p>
      <ol
        v-if="actividadesTrabajo.length > 0"
        class="mt-3 space-y-1 border-t border-borde pt-3 text-xs text-texto-3"
        aria-label="Job activity"
      >
        <li
          v-for="actividad in actividadesTrabajo"
          :key="actividad.id_reporte"
        >
          {{ actividad.mensaje }}<span v-if="actividad.pagina_inicio !== null"> · pages {{ actividad.pagina_inicio }}-{{ actividad.pagina_fin }}</span>
        </li>
      </ol>
      <p
        v-if="totalDeBloques > 0"
        class="mt-1 text-xs text-texto-3"
      >
        Analysis requires {{ totalDeBloques }} inference requests.
      </p>
    </Panel>

    <Panel
      v-if="resultado !== null"
      titulo="Result"
    >
      <h2 class="text-base font-semibold text-texto">
        Executive summary
      </h2>
      <p class="mt-1 text-sm text-texto-2">
        {{ resultado.resumenEjecutivo }}
      </p>

      <h2 class="mt-4 text-base font-semibold text-texto">
        Vulnerabilities
      </h2>

      <EstadoVacio
        v-if="resultado.riesgos.length === 0"
        titulo="No vulnerabilities found"
        texto="The model found no vulnerabilities in this document. This does not mean that none exist."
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
            v-for="riesgo in resultado.riesgos"
            :key="riesgo.clave"
            class="border-b border-borde"
          >
            <td class="px-2 py-1.5 align-top">
              <p class="font-medium text-texto">
                {{ riesgo.titulo }}
              </p>
              <p class="text-texto-2">
                {{ riesgo.descripcion }}
              </p>
            </td>
            <td class="px-2 py-1.5 align-top">
              <InsigniaEstado
                :texto="etiquetaConfianza(riesgo.confianza)"
                :tono="tonoDeConfianza(riesgo.confianza)"
              />
            </td>
            <td class="px-2 py-1.5 align-top text-texto-2">
              Pages {{ riesgo.evidencia.paginas.join(', ') }}
            </td>
          </tr>
        </tbody>
      </table>

      <div
        v-if="envioPendiente"
        class="mt-4 flex flex-wrap items-center gap-2"
      >
        <Boton
          id="reenviar-resultado"
          variante="secundario"
          @click="reenviarElResultado"
        >
          Retry sending
        </Boton>
      </div>
    </Panel>

    <Panel
      v-if="comparacion !== null"
      titulo="Comparison with previous analysis"
    >
      <dl class="grid gap-2 border border-borde bg-superficie-2 p-3 text-sm sm:grid-cols-3">
        <div>
          <dt class="text-texto-3">
            Fields detected before
          </dt>
          <dd class="text-texto">
            {{ comparacion?.campos_detectados_anterior ?? 0 }}
          </dd>
        </div>
        <div>
          <dt class="text-texto-3">
            Fields detected now
          </dt>
          <dd class="text-texto">
            {{ comparacion?.campos_detectados_actual ?? 0 }}
          </dd>
        </div>
        <div>
          <dt class="text-texto-3">
            Fields lost
          </dt>
          <dd class="text-texto">
            {{ comparacion?.campos_perdidos ?? 0 }}
          </dd>
        </div>
      </dl>

      <AvisoEnLinea
        v-if="avisoDeComparacion !== ''"
        class="mt-3"
        :mensaje="avisoDeComparacion"
        tono="alerta"
      />

      <AvisoEnLinea
        v-if="advertenciaDeComparacion !== ''"
        class="mt-3"
        :mensaje="advertenciaDeComparacion"
        tono="alerta"
      />

      <div class="mt-4 grid gap-4 sm:grid-cols-3">
        <div
          v-for="grupo in gruposDeComparacion"
          :key="grupo.titulo"
        >
          <h3 class="text-sm font-semibold text-texto-2">
            {{ grupo.titulo }}
          </h3>
          <ul
            v-if="grupo.riesgos.length > 0"
            class="mt-2 space-y-1 text-sm text-texto-2"
          >
            <li
              v-for="riesgo in grupo.riesgos"
              :key="riesgo.clave"
            >
              <span class="font-mono text-xs text-texto-3">
                {{ riesgo.clave }}
              </span>
              <span class="text-texto">{{ riesgo.titulo }}</span>
              <span
                v-if="riesgo.datos_cambiaron"
                class="text-texto-3"
              > · extracted data changed</span>
            </li>
          </ul>
          <p
            v-else
            class="mt-2 text-sm text-texto-3"
          >
            None.
          </p>
        </div>
      </div>
    </Panel>

    <DialogoDescargaModelo
      :abierto="dialogoModelo"
      :nombre-modelo="modeloEnCatalogo?.nombre ?? configuracion?.modelo ?? ''"
      :bytes-totales="bytesDelModelo"
      :descargando="estadoDelModelo?.estado === 'descargando'"
      :progreso="
        estadoDelModelo === null
          ? null
          : {
            porcentaje: estadoDelModelo.porcentaje,
            bytesDescargados: estadoDelModelo.bytesDescargados,
            bytesTotales: estadoDelModelo.bytesTotales,
            segundosRestantes: estadoDelModelo.segundosRestantes,
          }
      "
      :error="estadoDelModelo?.error?.mensaje ?? null"
      @cerrar="dialogoModelo = false"
      @descargar="descargarElModelo"
      @reintentar="descargarElModelo"
    />
  </div>
</template>
