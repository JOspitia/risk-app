import { flushPromises, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * La pantalla que dispara el analisis del documento (HU-07).
 *
 * Aqui se comprueba el **flujo de la pantalla**: que pide la plantilla, que
 * pide el PDF por la URL firmada, que el pipeline corre con el texto de las
 * paginas, que el resultado se envia con el cuerpo del contrato, que el
 * avance se ve y que un fallo se muestra sin perder el resultado (SP-09).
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
  },
]

/** La plantilla activa, como la entrega la API (snake_case). */
const PLANTILLA = {
  plantilla_id: 'e5f00000-0000-0000-0000-000000000000',
  version: 3,
  instruccion: 'Extrae los riesgos sin inventar datos.',
  esquema: { type: 'object', properties: { categoria: { type: 'string' } } },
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

async function montar(): Promise<VueWrapper> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      {
        path: '/documentos/:id/analisis',
        name: 'documento-analisis',
        component: DocumentoAnalisisView,
      },
    ],
  })
  await router.push(`/documentos/${DOCUMENTO_ID}/analisis`)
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

    // La plantilla la decide el servidor (SP-08).
    dobles.get.mockImplementation(async (ruta: string) => {
      if (ruta.includes('/plantillas/activa')) return respuestaOk(PLANTILLA)
      if (ruta.includes('/descarga')) {
        return respuestaOk({ url_firmada: URL_FIRMADA, caduca_en: 3600 })
      }
      if (ruta.includes('/trabajos/')) {
        return respuestaOk({
          id: TRABAJO_ID,
          documento_id: DOCUMENTO_ID,
          estado: 'en_proceso',
          progreso: 5,
          paso_actual: 'Extrayendo texto',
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
      if (ruta.includes('/progreso')) return respuestaOk({ id: TRABAJO_ID })
      return respuestaOk({ documento_id: DOCUMENTO_ID })
    })
    dobles.modeloEnCache.mockResolvedValue(true)
    dobles.extraerPaginasPdf.mockResolvedValue([...PAGINAS])
    dobles.crearMotorAnalisisWebllm.mockResolvedValue({ motor: MOTOR, cerrar: vi.fn() })
    dobles.analizarPaginas.mockResolvedValue(RESULTADO)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.useRealTimers()
  })

  it('pide la plantilla al entrar y pide el PDF por la URL firmada al analizar', async () => {
    const wrapper = await montar()

    // La plantilla la pide al servidor y la muestra.
    expect(dobles.get).toHaveBeenCalledWith('/api/v1/plantillas/activa')
    expect(wrapper.text()).toContain(PLANTILLA.plantilla_id)

    await pulsaAnalizar(wrapper)

    // El PDF se pide por la URL firmada: los bytes no pasan por la API (CA-10).
    expect(dobles.get).toHaveBeenCalledWith('/api/v1/documentos/{documento_id}/descarga', {
      params: { path: { documento_id: DOCUMENTO_ID } },
    })
    expect(urlsDescargadas).toEqual([URL_FIRMADA])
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
    expect(wrapper.text()).toContain('Analizar documento')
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

    const consola = wrapper.find('[aria-label="Consola del analisis"]')
    expect(consola.exists()).toBe(true)
    expect(consola.text()).toContain('PDF descargado en este equipo')
    expect(consola.text()).toContain('Solicitudes de inferencia previstas: 1.')
    expect(consola.text()).toContain('Inferencia local iniciada')
    expect(consola.text()).toContain('Bloque 1 de 1 completado')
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

    expect(wrapper.text()).toContain('Inferencia en curso: 00:03')
    expect(wrapper.text()).toContain('sin respuesta del modelo')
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

    expect(wrapper.text()).toContain('Bloque 17 de 50 analizado')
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

    expect(wrapper.text()).toContain('el resultado no se pudo enviar')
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

  it('un fallo del pipeline se muestra con su mensaje y no se envia nada', async () => {
    // Un PDF sin capa de texto: el ETL se detiene y no se persiste nada.
    dobles.extraerPaginasPdf.mockRejectedValue(
      new Error(
        'Este documento no tiene texto seleccionable. Necesita un OCR que todavia no esta disponible.',
      ),
    )

    const wrapper = await montar()

    await pulsaAnalizar(wrapper)

    const aviso = wrapper.find('[role="alert"]')
    expect(aviso.exists()).toBe(true)
    expect(aviso.text()).toContain('Este documento no tiene texto seleccionable')
    expect(
      dobles.post.mock.calls.some(([ruta]) => ruta === '/api/v1/documentos/{documento_id}/analisis'),
    ).toBe(false)
  })
})
