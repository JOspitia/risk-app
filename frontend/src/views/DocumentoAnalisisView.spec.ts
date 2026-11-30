import { flushPromises, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * La pantalla que dispara el analisis del documento (HU-07) y el reanálisis
 * con la plantilla vigente (HU-10).
 *
 * Aqui se comprueba el **flujo de la pantalla**: que pide la plantilla, que
 * pide el PDF por la URL firmada, que el pipeline corre con el texto de las
 * paginas, que el resultado se envia con el cuerpo del contrato, que el
 * avance se ve y que un fallo se muestra sin perder el resultado (SP-09).
 *
 * En el modo reanálisis se comprueba ademas que el trabajo se abre con su
 * propio endpoint, que sin reanálisis posible el flujo termina con el motivo
 * en pantalla (sin trabajo y sin PDF) y que la comparacion con el analisis
 * anterior se muestra cuando la API la devuelve.
 *
 * El pipeline, `pdf.js` y el motor del navegador van de mentira: lo que se
 * prueba es lo que decide la pantalla, no el motor.
 */
const dobles = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  modeloEnCache: vi.fn(),
  extraerPaginasPdf: vi.fn(),
  analizarPaginas: vi.fn(),
  crearMotorAnalisisWebllm: vi.fn(),
  crearMotorAnalisisDeepseek: vi.fn(),
}))

/**
 * El store del motor va de mentira: lo que interesa es la configuracion que
 * la pantalla usa, no como se pide.
 */
const tiendaMotor = vi.hoisted(() => ({
  configuracion: null as ConfiguracionMotor | null,
  modelos: [] as ModeloMotor[],
  cargados: true,
  cargando: false,
  error: null as string | null,
  cargar: vi.fn(async () => {}),
}))

vi.mock('@/api/supabase', () => ({
  supabase: { auth: { getSession: vi.fn(async () => ({ data: { session: null } })) } },
}))
vi.mock('@/api/cliente', async (importOriginal) => {
  const original = await importOriginal<typeof import('@/api/cliente')>()
  return {
    ...original,
    cliente: { GET: dobles.get, POST: dobles.post },
  }
})
vi.mock('@/services/motorNavegador', async (importOriginal) => {
  const original = await importOriginal<typeof import('@/services/motorNavegador')>()
  return { ...original, modeloEnCache: dobles.modeloEnCache }
})
vi.mock('@/services/motorAnalisisWebllm', () => ({
  crearMotorAnalisisWebllm: dobles.crearMotorAnalisisWebllm,
}))
vi.mock('@/services/motorAnalisisDeepseek', () => ({
  crearMotorAnalisisDeepseek: dobles.crearMotorAnalisisDeepseek,
}))
vi.mock('@/services/pipelineAnalisis', async (importOriginal) => {
  const original = await importOriginal<typeof import('@/services/pipelineAnalisis')>()
  return { ...original, analizarPaginas: dobles.analizarPaginas }
})
vi.mock('@/services/pipelinePdf', () => ({
  extraerPaginasPdf: dobles.extraerPaginasPdf,
}))
vi.mock('@/stores/motor', () => ({
  useMotorStore: () => tiendaMotor,
}))

import type {
  MotorAnalisis,
  PlantillaAnalisis,
  ProgresoAnalisis,
  ResultadoAnalisis,
} from '@/services/pipelineAnalisis'
import type { ConfiguracionMotor, ModeloMotor } from '@/stores/motor'
import DocumentoAnalisisView from '@/views/DocumentoAnalisisView.vue'
import { encolarDocumento } from '@/services/colaAnalisis'

/** Lo que la pantalla recibe del pipeline. */
type OpcionesDeAnalisis = {
  plantilla: PlantillaAnalisis
  paginasPorBloque: number
  solapamiento: number
  temperatura: number
  motor: MotorAnalisis
  alProgresar?: (evento: ProgresoAnalisis) => void
}

const DOCUMENTO_ID = 'd0c00000-0000-0000-0000-000000000000'
const TRABAJO_ID = 'a0b00000-0000-0000-0000-000000000000'
const URL_FIRMADA = 'https://almacenamiento.example/documento.pdf?firma=abc'

const MODELO = 'Llama-3.2-3B-Instruct-q4f16_1-MLC'

const CONFIGURACION: ConfiguracionMotor = {
  modelo: MODELO,
  origen_modelo: 'usuario',
  modo_ejecucion: 'navegador_local',
  ventana_contexto: 4096,
  tamano_chunk_paginas: 3,
  tamano_chunk_paginas_calculado: true,
  overlap_paginas: 1,
  temperatura: 0.1,
  modelo_disponible: true,
  modelo_sugerido: MODELO,
  puede_usar_sugerido: true,
}

const MODELOS: ModeloMotor[] = [
  {
    clave: MODELO,
    nombre: 'Llama 3.2 3B',
    ventana_contexto: 4096,
    vram_estimada_mb: 2200,
    requiere_shader_f16: false,
    modo_thinking: false,
    recomendado_extraccion: true,
    nota: null,
    proveedor: 'webllm',
    estado: 'activo',
  },
]

/** La plantilla activa, como la entrega la API (snake_case). */
const PLANTILLA = {
  plantilla_id: 'e5f00000-0000-0000-0000-000000000000',
  version: 3,
  instruccion: 'Extrae los riesgos sin inventar datos.',
  esquema: { type: 'object', properties: { categoria: { type: 'string' } } },
}
const PLANTILLA_RESOURCE = {
  ...PLANTILLA,
  nombre: 'Informe de vulnerabilidades v1',
  activa: true,
  organizacion_id: 'c41a0000-0000-0000-0000-000000000000',
  es_del_sistema: false,
}
const PLANTILLA_ALTERNATIVA = {
  ...PLANTILLA_RESOURCE,
  plantilla_id: 'e5f00000-0000-0000-0000-000000000001',
  nombre: 'Resumen priorizado de vulnerabilidades',
  activa: true,
  esquema: { type: 'object', properties: { prioridad: { type: 'string' } } },
}
const PLANTILLA_INACTIVA = {
  ...PLANTILLA_ALTERNATIVA,
  plantilla_id: 'e5f00000-0000-0000-0000-000000000002',
  nombre: 'Plantilla inactiva de prueba',
  activa: false,
}

const PAGINAS = ['Texto de la pagina uno', 'Texto de la pagina dos']

const RIESGO = {
  clave: 'r-1',
  titulo: 'Credenciales en texto plano',
  descripcion: 'El documento muestra una contrasena en claro.',
  datos: { categoria: 'operativo' },
  evidencia: { paginas: [2], cita: 'Contrasena: clave-de-ejemplo' },
  confianza: 'alta' as const,
}

const RESULTADO: ResultadoAnalisis = {
  plantillaId: PLANTILLA.plantilla_id,
  plantillaVersion: PLANTILLA.version,
  resumenEjecutivo: 'El documento tiene una credencial en texto plano.',
  riesgos: [RIESGO],
  bloques: [
    {
      indice: 0,
      paginaInicio: 1,
      paginaFin: 2,
      texto: 'Texto de la pagina uno\nTexto de la pagina dos',
      resumen: 'Resumen del primer bloque.',
      riesgos: [RIESGO],
    },
  ],
}

/** El motor del navegador: aqui no se genera nada. */
const MOTOR: MotorAnalisis = { generarJson: vi.fn() }

/** Como responde la API cuando todo va bien. */
function respuestaOk(datos: unknown): {
  data: { data: unknown }
  response: { ok: true; status: number }
  error: undefined
} {
  return { data: { data: datos }, response: { ok: true, status: 200 }, error: undefined }
}

/** Como responde la API cuando algo falla. */
function respuestaError(
  mensaje: string,
  codigo: string,
  estado: number,
): {
  data: undefined
  response: { ok: false; status: number }
  error: { message: string; errors: { codigo: string; detalle: string }[] }
} {
  return {
    data: undefined,
    response: { ok: false, status: estado },
    error: { message: mensaje, errors: [{ codigo: codigo, detalle: mensaje }] },
  }
}

/** Las URLs de descarga que se pidieron al almacenamiento privado. */
let urlsDescargadas: string[] = []

async function montar(modo: 'analisis' | 'reanalisis' = 'analisis'): Promise<VueWrapper> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      {
        path: '/documentos/:id/analisis',
        name: 'documento-analisis',
        component: DocumentoAnalisisView,
      },
      {
        path: '/documentos/:id/reanalisis',
        name: 'documento-reanalisis',
        component: DocumentoAnalisisView,
      },
      {
        path: '/documentos/:id',
        name: 'documento-detalle',
        component: { template: '<div />' },
      },
      {
        path: '/documentos',
        name: 'documentos',
        component: { template: '<div />' },
      },
    ],
  })
  await router.push(
    modo === 'reanalisis'
      ? `/documentos/${DOCUMENTO_ID}/reanalisis`
      : `/documentos/${DOCUMENTO_ID}/analisis`,
  )
  await router.isReady()
  const wrapper = mount(DocumentoAnalisisView, { global: { plugins: [router] } })
  await flushPromises()
  return wrapper
}

/** Pulsa el boton de analizar y espera a que la pantalla se quede quieta. */
async function pulsaAnalizar(wrapper: VueWrapper): Promise<void> {
  await wrapper.find('#analizar-documento').trigger('click')
  await flushPromises()
}

/** Pulsa el boton de reanalizar y espera a que la pantalla se quede quieta. */
async function pulsaReanalizar(wrapper: VueWrapper): Promise<void> {
  await wrapper.find('#reanalizar-documento').trigger('click')
  await flushPromises()
}

/** La llamada al pipeline, con el texto y las opciones que recibio. */
function llamadaAlPipeline(): { paginas: string[]; opciones: OpcionesDeAnalisis } {
  const llamada = dobles.analizarPaginas.mock.calls[0] as unknown[] | undefined
  const [paginas, opciones] = llamada ?? []
  return {
    paginas: paginas as string[],
    opciones: opciones as OpcionesDeAnalisis,
  }
}

describe('DocumentoAnalisisView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())

    dobles.get.mockReset()
    dobles.post.mockReset()
    dobles.modeloEnCache.mockReset()
    dobles.extraerPaginasPdf.mockReset()
    dobles.analizarPaginas.mockReset()
    dobles.crearMotorAnalisisWebllm.mockReset()
    dobles.crearMotorAnalisisDeepseek.mockReset()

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

    // La API entrega las opciones visibles; el analista escoge una.
    dobles.get.mockImplementation(async (ruta: string) => {
      if (ruta === '/api/v1/plantillas') {
        return respuestaOk([PLANTILLA_RESOURCE, PLANTILLA_ALTERNATIVA, PLANTILLA_INACTIVA])
      }
      if (ruta.includes('/plantillas/activa')) return respuestaOk(PLANTILLA)
      if (ruta.includes('/reanalisis')) {
        return respuestaOk({ se_puede_reanalizar: true, motivo: null })
      }
      if (ruta.includes('/descarga')) {
        return respuestaOk({ url_firmada: URL_FIRMADA, caduca_en: 3600 })
      }
      if (ruta.includes('/trabajos/')) {
        return respuestaOk({
          id: TRABAJO_ID,
          documento_id: DOCUMENTO_ID,
          estado: 'en_proceso',
          progreso: 5,
          paso_actual: 'Extracting text',
          modo: 'navegador_local',
          iniciado_en: new Date().toISOString(),
          finalizado_en: null,
          duracion_ms: null,
          error_mensaje: null,
          creado_en: new Date().toISOString(),
          actividades: [],
        })
      }
      throw new Error(`Ruta sin stub: ${ruta}`)
    })
    dobles.post.mockImplementation(async (ruta: string) => {
      if (ruta === '/api/v1/trabajos') {
        return { ...respuestaOk({ id: TRABAJO_ID, estado: 'en_cola', progreso: 0 }), response: { ok: true, status: 201 } }
      }
      if (ruta === '/api/v1/documentos/{documento_id}/reanalisis') {
        return {
          ...respuestaOk({
            trabajo_id: TRABAJO_ID,
            documento_id: DOCUMENTO_ID,
            plantilla_id: PLANTILLA.plantilla_id,
            plantilla_version: PLANTILLA.version,
          }),
          response: { ok: true, status: 201 },
        }
      }
      if (ruta.includes('/progreso')) return respuestaOk({ id: TRABAJO_ID })
      return respuestaOk({ documento_id: DOCUMENTO_ID })
    })
    dobles.modeloEnCache.mockResolvedValue(true)
    dobles.extraerPaginasPdf.mockResolvedValue([...PAGINAS])
    dobles.crearMotorAnalisisWebllm.mockResolvedValue({ motor: MOTOR, cerrar: vi.fn() })
    dobles.crearMotorAnalisisDeepseek.mockReturnValue({ motor: MOTOR, cerrar: vi.fn() })
    dobles.analizarPaginas.mockResolvedValue(RESULTADO)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.useRealTimers()
  })

  it('lista plantillas legibles y pide el PDF por URL firmada al analizar', async () => {
    const wrapper = await montar()

    expect(dobles.get).toHaveBeenCalledWith('/api/v1/plantillas')
    expect(wrapper.text()).toContain('Informe de vulnerabilidades v1 · v3')
    expect(wrapper.find('#plantilla-analisis').text()).toContain(
      'Resumen priorizado de vulnerabilidades · v3',
    )
    expect(wrapper.find('#plantilla-analisis').text()).not.toContain(
      'Plantilla inactiva de prueba',
    )

    await pulsaAnalizar(wrapper)

    // El PDF se pide por la URL firmada: los bytes no pasan por la API (CA-10).
    expect(dobles.get).toHaveBeenCalledWith('/api/v1/documentos/{documento_id}/descarga', {
      params: { path: { documento_id: DOCUMENTO_ID } },
    })
    expect(urlsDescargadas).toEqual([URL_FIRMADA])
  })

  it('no exige descargar el modelo local cuando el proveedor seleccionado es DeepSeek', async () => {
    const modeloDeepseek: ModeloMotor = {
      clave: 'deepseek-chat',
      nombre: 'DeepSeek Chat (cloud test)',
      ventana_contexto: 65536,
      vram_estimada_mb: 0,
      requiere_shader_f16: false,
      modo_thinking: false,
      recomendado_extraccion: false,
      nota: 'Cloud provider',
      proveedor: 'deepseek',
      estado: 'activo',
    }
    tiendaMotor.configuracion = {
      ...CONFIGURACION,
      modelo: modeloDeepseek.clave,
      ventana_contexto: modeloDeepseek.ventana_contexto,
    }
    tiendaMotor.modelos = [modeloDeepseek]

    const wrapper = await montar()

    expect(wrapper.text()).toContain('no model download is needed')
    expect(wrapper.text()).toContain('text extracted from this document will be sent to DeepSeek')
    expect(wrapper.text()).not.toContain('Model not downloaded')
    expect(wrapper.find('#analizar-documento').attributes('disabled')).toBeUndefined()

    await pulsaAnalizar(wrapper)

    expect(dobles.modeloEnCache).not.toHaveBeenCalled()
    expect(dobles.crearMotorAnalisisDeepseek).toHaveBeenCalledOnce()
    expect(dobles.crearMotorAnalisisWebllm).not.toHaveBeenCalled()
  })

  it('usa la plantilla elegida para el pipeline y el resultado', async () => {
    const wrapper = await montar()

    await wrapper.find('#plantilla-analisis').setValue(PLANTILLA_ALTERNATIVA.plantilla_id)
    dobles.analizarPaginas.mockResolvedValue({
      ...RESULTADO,
      plantillaId: PLANTILLA_ALTERNATIVA.plantilla_id,
      plantillaVersion: PLANTILLA_ALTERNATIVA.version,
    })
    await pulsaAnalizar(wrapper)

    const opciones = dobles.analizarPaginas.mock.calls[0]?.[1]
    expect(opciones?.plantilla).toEqual({
      plantillaId: PLANTILLA_ALTERNATIVA.plantilla_id,
      version: PLANTILLA_ALTERNATIVA.version,
      instruccion: PLANTILLA_ALTERNATIVA.instruccion,
      esquema: PLANTILLA_ALTERNATIVA.esquema,
    })
    const envio = dobles.post.mock.calls.find(
      ([ruta]) => ruta === '/api/v1/documentos/{documento_id}/analisis',
    )
    expect(envio?.[1]).toMatchObject({
      body: {
        plantillaId: PLANTILLA_ALTERNATIVA.plantilla_id,
        plantillaVersion: PLANTILLA_ALTERNATIVA.version,
      },
    })
  })

  it('procesa los documentos de la cola secuencialmente y crea un trabajo por documento', async () => {
    const documentos = [
      DOCUMENTO_ID,
      ...Array.from({ length: 4 }, (_, indice) =>
        `d0c00000-0000-0000-0000-${String(indice + 2).padStart(12, '0')}`,
      ),
    ]
    documentos.forEach(encolarDocumento)

    const wrapper = await montar()
    await flushPromises()

    const aperturas = dobles.post.mock.calls.filter(([ruta]) => ruta === '/api/v1/trabajos')
    const resultados = dobles.post.mock.calls.filter(
      ([ruta]) => ruta === '/api/v1/documentos/{documento_id}/analisis',
    )
    expect(aperturas).toHaveLength(5)
    expect(aperturas.map(([, opciones]) => (opciones as { body: { documento_id: string } }).body.documento_id))
      .toEqual(documentos)
    expect(resultados).toHaveLength(5)
    expect(resultados.map(([, opciones]) =>
      (opciones as { params: { path: { documento_id: string } } }).params.path.documento_id,
    )).toEqual(documentos)
    expect(wrapper.text()).toContain('Analyze document')
  })

  it('el pipeline recibe el texto de las paginas, la plantilla y el motor, y el resultado se envia al backend', async () => {
    const wrapper = await montar()

    await pulsaAnalizar(wrapper)

    const { paginas, opciones } = llamadaAlPipeline()
    expect(paginas).toEqual(PAGINAS)
    expect(opciones.plantilla).toEqual({
      plantillaId: PLANTILLA.plantilla_id,
      version: PLANTILLA.version,
      instruccion: PLANTILLA.instruccion,
      esquema: PLANTILLA.esquema,
    })
    expect(opciones.motor).toBe(MOTOR)
    // El tamano de bloque sale de la ventana del modelo (CA-03).
    expect(opciones.paginasPorBloque).toBe(3)
    expect(opciones.solapamiento).toBe(CONFIGURACION.overlap_paginas)

    // El envio lleva el cuerpo del contrato.
    expect(dobles.post).toHaveBeenCalledWith('/api/v1/documentos/{documento_id}/analisis', {
      params: { path: { documento_id: DOCUMENTO_ID } },
      body: {
        plantillaId: RESULTADO.plantillaId,
        plantillaVersion: RESULTADO.plantillaVersion,
        resumenEjecutivo: RESULTADO.resumenEjecutivo,
        riesgos: RESULTADO.riesgos,
        bloques: [
          {
            indice: 0,
            paginaInicio: 1,
            paginaFin: 2,
            resumen: 'Resumen del primer bloque.',
            riesgos: [RIESGO],
          },
        ],
      },
    })
    // Y el texto del documento no viaja: solo el resultado ya procesado.
    const llamadaAnalisis = dobles.post.mock.calls.find(
      ([ruta]) => ruta === '/api/v1/documentos/{documento_id}/analisis',
    )
    const cuerpo = llamadaAnalisis?.[1] as { body: Record<string, unknown> }
    expect(JSON.stringify(cuerpo.body)).not.toContain('Texto de la pagina uno')
  })

  it('muestra una mini consola de etapas debajo del boton sin exponer el texto extraido', async () => {
    dobles.analizarPaginas.mockImplementation(
      async (_paginas: string[], opciones: OpcionesDeAnalisis) => {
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
    expect(consola.text()).not.toContain('Texto de la pagina uno')
  })

  it('indica que la inferencia sigue esperando y actualiza el tiempo sin mostrar texto generado', async () => {
    dobles.analizarPaginas.mockImplementation(() => new Promise(() => {}))
    const wrapper = await montar()
    vi.useFakeTimers()

    await wrapper.find('#analizar-documento').trigger('click')
    await vi.advanceTimersByTimeAsync(0)
    await flushPromises()
    await vi.advanceTimersByTimeAsync(3000)
    await flushPromises()

    expect(wrapper.text()).toContain('Inference in progress: 00:03')
    expect(wrapper.text()).toContain('no response from the model yet')
    expect(wrapper.text()).not.toContain('Extrayendo el texto del PDF, pagina a pagina')
    expect(wrapper.text()).not.toContain('Texto de la pagina uno')
  })

  it('el avance muestra el bloque actual y el total', async () => {
    // CA-09: el avance se reporta en cada bloque, con el bloque actual y el total.
    dobles.analizarPaginas.mockImplementation(
      async (_paginas: string[], opciones: OpcionesDeAnalisis) => {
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

  it('un fallo del envio se muestra y deja reintentar el envio sin volver a analizar', async () => {
    // SP-09: el analisis esta hecho, lo que falta es mandarlo.
    dobles.post.mockImplementation(async (ruta: string) => {
      if (ruta === '/api/v1/trabajos') {
        return { ...respuestaOk({ id: TRABAJO_ID, estado: 'en_cola', progreso: 0 }), response: { ok: true, status: 201 } }
      }
      if (ruta.includes('/progreso')) return respuestaOk({ id: TRABAJO_ID })
      return respuestaError('El analisis no cumple la plantilla.', 'analisis_invalido', 422)
    })

    const wrapper = await montar()

    await pulsaAnalizar(wrapper)

    expect(wrapper.text()).toContain('the result could not be sent')
    const reintentar = wrapper.find('#reenviar-resultado')
    expect(reintentar.exists()).toBe(true)

    await reintentar.trigger('click')
    await flushPromises()

    // El reintento manda el resultado otra vez, sin volver a analizar.
    expect(
      dobles.post.mock.calls.filter(([ruta]) => ruta === '/api/v1/documentos/{documento_id}/analisis'),
    ).toHaveLength(2)
    expect(dobles.analizarPaginas).toHaveBeenCalledTimes(1)
  })

  it('un fallo al reportar progreso no muestra un falso fallo cuando el resultado se guardó', async () => {
    dobles.post.mockImplementation(async (ruta: string) => {
      if (ruta === '/api/v1/trabajos') {
        return { ...respuestaOk({ id: TRABAJO_ID, estado: 'en_cola', progreso: 0 }), response: { ok: true, status: 201 } }
      }
      if (ruta.includes('/progreso')) {
        return respuestaError('Progress unavailable.', 'no_disponible', 503)
      }
      return respuestaOk({ documento_id: DOCUMENTO_ID })
    })

    const wrapper = await montar()
    await pulsaAnalizar(wrapper)
    await vi.waitFor(() => {
      expect(wrapper.text()).toContain('Analysis completed and saved successfully. Returning to reports...')
    }, { timeout: 4000 })

    expect(wrapper.text()).not.toContain('the result could not be sent')
    expect(wrapper.find('#reenviar-resultado').exists()).toBe(false)
  })

  it('un fallo del pipeline se muestra con su mensaje y no se envia nada', async () => {
    // Un PDF sin capa de texto: el ETL se detiene y no se persiste nada.
    dobles.extraerPaginasPdf.mockRejectedValue(
      new Error(
        'This document has no selectable text. It needs an OCR that is not available yet.',
      ),
    )

    const wrapper = await montar()

    await pulsaAnalizar(wrapper)

    const aviso = wrapper.find('[role="alert"]')
    expect(aviso.exists()).toBe(true)
    expect(aviso.text()).toContain('This document has no selectable text')
    expect(
      dobles.post.mock.calls.some(([ruta]) => ruta === '/api/v1/documentos/{documento_id}/analisis'),
    ).toBe(false)
  })

  it('en la ruta de reanálisis abre el trabajo con su propio endpoint y no con el de trabajos', async () => {
    const wrapper = await montar('reanalisis')

    await pulsaReanalizar(wrapper)

    const aperturas = dobles.post.mock.calls.filter(
      ([ruta]) => ruta === '/api/v1/documentos/{documento_id}/reanalisis',
    )
    expect(aperturas).toHaveLength(1)
    expect(dobles.post.mock.calls.some(([ruta]) => ruta === '/api/v1/trabajos')).toBe(false)

    // El reanálisis no pide el archivo a la persona: el PDF se descarga del
    // almacenamiento privado por la URL firmada (CA-01).
    expect(dobles.get).toHaveBeenCalledWith('/api/v1/documentos/{documento_id}/descarga', {
      params: { path: { documento_id: DOCUMENTO_ID } },
    })
    expect(urlsDescargadas).toEqual([URL_FIRMADA])
  })

  it('sin reanálisis posible no abre trabajo, no descarga el PDF y muestra el motivo', async () => {
    dobles.get.mockImplementation(async (ruta: string) => {
      if (ruta === '/api/v1/plantillas') {
        return respuestaOk([PLANTILLA_RESOURCE, PLANTILLA_ALTERNATIVA, PLANTILLA_INACTIVA])
      }
      if (ruta.includes('/plantillas/activa')) return respuestaOk(PLANTILLA)
      if (ruta.includes('/reanalisis')) {
        return respuestaOk({ se_puede_reanalizar: false, motivo: 'plantilla_sin_cambio' })
      }
      throw new Error(`Ruta sin stub: ${ruta}`)
    })

    const wrapper = await montar('reanalisis')

    expect(wrapper.text()).toContain('The template did not change since the previous analysis')
    expect(
      dobles.post.mock.calls.some(
        ([ruta]) => ruta === '/api/v1/documentos/{documento_id}/reanalisis',
      ),
    ).toBe(false)
    expect(dobles.get.mock.calls.some(([ruta]) => ruta.includes('/descarga'))).toBe(false)
    expect(urlsDescargadas).toEqual([])
    // El boton queda deshabilitado: no hay nada que reanálisis.
    expect(wrapper.find('#reanalizar-documento').attributes('disabled')).toBeDefined()
  })

  it('muestra la comparación con el análisis anterior cuando la API la devuelve', async () => {
    dobles.post.mockImplementation(async (ruta: string) => {
      if (ruta === '/api/v1/trabajos') {
        return { ...respuestaOk({ id: TRABAJO_ID, estado: 'en_cola', progreso: 0 }), response: { ok: true, status: 201 } }
      }
      if (ruta === '/api/v1/documentos/{documento_id}/reanalisis') {
        return {
          ...respuestaOk({
            trabajo_id: TRABAJO_ID,
            documento_id: DOCUMENTO_ID,
            plantilla_id: PLANTILLA.plantilla_id,
            plantilla_version: PLANTILLA.version,
          }),
          response: { ok: true, status: 201 },
        }
      }
      if (ruta.includes('/progreso')) return respuestaOk({ id: TRABAJO_ID })
      if (ruta === '/api/v1/documentos/{documento_id}/analisis') {
        return respuestaOk({
          documento_id: DOCUMENTO_ID,
          resumen_ejecutivo: 'El documento tiene una credencial en texto plano.',
          total_bloques: 1,
          comparacion: {
            campos_detectados_anterior: 5,
            campos_detectados_actual: 3,
            campos_perdidos: 2,
            persisten: [{ clave: 'r-a', titulo: 'Riesgo que persiste', datos_cambiaron: false }],
            nuevos: [{ clave: 'r-c', titulo: 'Riesgo nuevo', datos_cambiaron: false }],
            desaparecidos: [
              { clave: 'r-d', titulo: 'Riesgo que desapareció', datos_cambiaron: false },
            ],
            aviso: 'El reanálisis detectó 2 campos menos que el análisis anterior.',
            advertencia_plantilla:
              'Las plantillas son distintas: los riesgos se extrajeron con criterios diferentes.',
          },
        })
      }
      return respuestaOk({ documento_id: DOCUMENTO_ID })
    })

    const wrapper = await montar('reanalisis')

    await pulsaReanalizar(wrapper)

    expect(wrapper.text()).toContain('Comparison with previous analysis')
    expect(wrapper.text()).toContain('Fields detected before')
    expect(wrapper.text()).toContain('Fields detected now')
    expect(wrapper.text()).toContain('Fields lost')
    expect(wrapper.text()).toContain('Riesgo que persiste')
    expect(wrapper.text()).toContain('Riesgo nuevo')
    expect(wrapper.text()).toContain('Riesgo que desapareció')
    expect(wrapper.text()).toContain('El reanálisis detectó 2 campos menos que el análisis anterior.')
    expect(wrapper.text()).toContain('Las plantillas son distintas')
  })
})
