import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { ConfiguracionMotor, ModeloMotor } from '@/stores/motor'

const motor = vi.hoisted(() => ({
  configuracion: null as ConfiguracionMotor | null,
  configuracionDeOrganizacion: null as ConfiguracionMotor | null,
  modelos: [] as ModeloMotor[],
  cargados: true,
  cargando: false,
  error: null as string | null,
  cargar: vi.fn(async () => {}),
  cargarDeOrganizacion: vi.fn(async () => {}),
  guardar: vi.fn(async () => ({
    ok: true as const,
    mensaje: 'Engine configuration guardada',
    configuracion: null,
  })),
  borrarPersonal: vi.fn(async () => ({
    ok: true as const,
    mensaje: 'Personal configuration removed',
    configuracion: null,
  })),
}))

vi.mock('@/stores/motor', () => ({
  useMotorStore: () => motor,
}))

const permisos = vi.hoisted(() => ({
  concedidos: ['configuracion.ver'] as string[],
}))

vi.mock('@/stores/permisos', () => ({
  usePermisosStore: () => ({
    get permisos() {
      return permisos.concedidos
    },
    tiene: (permiso: string) => permisos.concedidos.includes(permiso),
  }),
}))

/**
 * La capacidad del equipo.
 *
 * WebGPU no existe en el navegador de pruebas: lo que se comprueba aqui es
 * lo que la pantalla decide con ese resultado.
 */
const capacidad = vi.hoisted(() => ({
  capacidad: null as {
    webgpu: boolean
    vram_estimada_mb: number | null
    motivo: string | null
  } | null,
  espacio: null as { cuotaMb: number; libreMb: number } | null,
  detectando: false,
  compatible: true,
  motivo: null as string | null,
  vramEstimadaMb: 4000 as number | null,
  detectar: vi.fn(async () => {}),
}))

vi.mock('@/stores/capacidad', () => ({
  useCapacidadStore: () => capacidad,
}))

/**
 * El motor, simulado.
 *
 * La descarga real son cientos de megabytes: aqui se simula el motor y la
 * cache del navegador.
 */
const webllm = vi.hoisted(() => ({
  enCache: new Set<string>(),
  crear: vi.fn(),
  borrar: vi.fn(),
  tiene: vi.fn(),
}))

vi.mock('@mlc-ai/web-llm', () => ({
  CreateWebWorkerMLCEngine: webllm.crear,
  hasModelInCache: webllm.tiene,
  deleteModelAllInfoInCache: webllm.borrar,
}))

import MotorConfigView from '@/views/MotorConfigView.vue'
import { simularAlmacenamiento } from '@/testing/almacenamientoSimulado'
import { simularCoordinacionWebllm } from '@/testing/webllmNavegadorSimulado'

const MODELO_LIGERO = 'gemma3-1b-it-q4f16_1-MLC'
const MODELO_EQUILIBRIO = 'Llama-3.2-3B-Instruct-q4f16_1-MLC'
const MODELO_PESADO = 'Qwen3-4B-q4f16_1-MLC'
let restaurarCoordinacion: () => void

const MODELOS: ModeloMotor[] = [
  {
    clave: MODELO_LIGERO,
    nombre: 'Gemma 3 1B',
    ventana_contexto: 4096,
    vram_estimada_mb: 711,
    requiere_shader_f16: false,
    modo_thinking: false,
    recomendado_extraccion: false,
    nota: 'La mas ligera con capacidad util',
    proveedor: 'webllm',
    estado: 'activo',
  },
  {
    clave: MODELO_EQUILIBRIO,
    nombre: 'Llama 3.2 3B',
    ventana_contexto: 4096,
    vram_estimada_mb: 2200,
    requiere_shader_f16: false,
    modo_thinking: false,
    recomendado_extraccion: true,
    nota: 'Buen equilibrio capacidad / VRAM',
    proveedor: 'webllm',
    estado: 'activo',
  },
  {
    clave: MODELO_PESADO,
    nombre: 'Qwen3 4B',
    ventana_contexto: 4096,
    vram_estimada_mb: 3400,
    requiere_shader_f16: false,
    modo_thinking: true,
    recomendado_extraccion: false,
    nota: 'Modo thinking: penaliza latencia',
    proveedor: 'webllm',
    estado: 'activo',
  },
]

function configuracionDe(modelo: string): ConfiguracionMotor {
  return {
    modelo: modelo,
    origen_modelo: 'usuario',
    modo_ejecucion: 'navegador_local',
    ventana_contexto: 4096,
    tamano_chunk_paginas: 3,
    tamano_chunk_paginas_calculado: true,
    overlap_paginas: 1,
    temperatura: 0.1,
    modelo_disponible: true,
    modelo_sugerido: MODELO_EQUILIBRIO,
    puede_usar_sugerido: true,
  }
}

async function montar() {
  const wrapper = mount(MotorConfigView)
  await flushPromises()
  return wrapper
}

describe('MotorConfigView', () => {
  beforeEach(() => {
    restaurarCoordinacion = simularCoordinacionWebllm()
    setActivePinia(createPinia())
    motor.configuracion = configuracionDe(MODELO_LIGERO)
    motor.configuracionDeOrganizacion = null
    motor.modelos = [...MODELOS]
    motor.cargados = true
    motor.cargando = false
    motor.error = null
    motor.cargar.mockClear()
    motor.cargarDeOrganizacion.mockClear()
    motor.guardar.mockClear()
    motor.borrarPersonal.mockClear()
    permisos.concedidos = ['configuracion.ver']
    capacidad.capacidad = { webgpu: true, vram_estimada_mb: 4000, motivo: null }
    capacidad.espacio = { cuotaMb: 102400, libreMb: 101376 }
    capacidad.detectando = false
    capacidad.compatible = true
    capacidad.motivo = null
    capacidad.vramEstimadaMb = 4000
    capacidad.detectar.mockClear()
    webllm.enCache.clear()
    webllm.crear.mockReset()
    webllm.borrar.mockReset()
    webllm.tiene.mockReset()
    webllm.tiene.mockImplementation(
      async (modeloId: string) => webllm.enCache.has(modeloId),
    )
    webllm.borrar.mockResolvedValue(undefined)
    webllm.crear.mockResolvedValue({})
  })

  it('sugiere el modelo del equipo y no lo aplica solo', async () => {
    // CA-06: la sugerencia se muestra, pero la persona decide.
    const wrapper = await montar()

    expect(wrapper.text()).toContain('Use this model')
    expect(wrapper.text()).toContain('Llama 3.2 3B')
    // No se guardo nada: la sugerencia no se aplica sola.
    expect(motor.guardar).not.toHaveBeenCalled()

    // Elegirla tampoco guarda: solo la deja seleccionada.
    await wrapper.find('#usar-sugerido').trigger('click')
    await flushPromises()

    expect((wrapper.find('#modelo').element as HTMLSelectElement).value).toBe(
      MODELO_EQUILIBRIO,
    )
    expect(motor.guardar).not.toHaveBeenCalled()
  })

  it('mantiene visible un modelo antiguo sobre el tope y exige cambiarlo', async () => {
    motor.configuracion = configuracionDe(MODELO_PESADO)

    const wrapper = await montar()
    const opcionPesada = wrapper.find(`#modelo option[value="${MODELO_PESADO}"]`)

    expect(opcionPesada.exists()).toBe(true)
    expect(opcionPesada.text()).toContain('exceeds the 3072 MB limit')
    expect(wrapper.text()).toContain('The saved model exceeds the')
    expect(wrapper.find('#guardar-configuracion').attributes('disabled')).toBeDefined()

    await wrapper.find('#modelo').setValue(MODELO_EQUILIBRIO)
    expect(wrapper.find('#guardar-configuracion').attributes('disabled')).toBeUndefined()
  })

  it('advierte con la cifra cuando el modelo no cabe en el equipo', async () => {
    // CA-07 y SP-03: la advertencia lleva la cifra, y el guardado no falla.
    capacidad.vramEstimadaMb = 1000
    motor.configuracion = configuracionDe(MODELO_EQUILIBRIO)

    const wrapper = await montar()

    expect(wrapper.text()).toContain('needs 2200 MB of VRAM')
    expect(wrapper.text()).toContain('the device reports 1000 MB')
    // El modelo que no cabe no bloquea el guardado: la deteccion es
    // aproximada.
    expect(wrapper.find('#guardar-configuracion').attributes('disabled')).toBeUndefined()
  })

  it('el ambito de la organizacion solo se ofrece con el permiso', async () => {
    // SP-01: la politica del equipo la edita quien tenga `configuracion.editar`.
    const sinPermiso = await montar()
    const opcionesSinPermiso = sinPermiso.findAll('#ambito option')
    expect(opcionesSinPermiso).toHaveLength(1)
    expect(opcionesSinPermiso[0]?.text()).toBe('My configuration')

    permisos.concedidos = ['configuracion.ver', 'configuracion.editar']
    const conPermiso = await montar()
    const opcionesConPermiso = conPermiso.findAll('#ambito option')
    expect(opcionesConPermiso).toHaveLength(2)
    expect(opcionesConPermiso[1]?.text()).toBe('Organization policy')
  })

  it('la persistencia se pide dentro del manejador del clic', async () => {
    // CA-04: `navigator.storage.persist()` sale del manejador del boton de
    // descarga, y no al cargar la pagina.
    const almacenamiento = simularAlmacenamiento()
    motor.configuracion = configuracionDe(MODELO_EQUILIBRIO)

    const wrapper = await montar()
    await flushPromises()

    // Al entrar no se pide: pedirlo al cargar es pedirlo sin que nadie haya
    // hecho nada.
    expect(almacenamiento.llamadasPersist).toBe(0)

    await wrapper.find('#descargar-modelo').trigger('click')
    await wrapper.find('#confirmar-descarga').trigger('click')
    await flushPromises()

    expect(almacenamiento.llamadasPersist).toBe(1)
    almacenamiento.restaurar()
  })

  it('el progreso de la descarga muestra porcentaje, bytes y tiempo restante', async () => {
    // CA-05: el progreso es visible y dice las tres cosas.
    motor.configuracion = configuracionDe(MODELO_EQUILIBRIO)
    let terminarDescarga: (() => void) | undefined
    webllm.crear.mockImplementation(
      async (
        _worker: Worker,
        _modeloId: string,
        configuracion: {
          initProgressCallback?: (reporte: {
            progress: number
            timeElapsed: number
            text: string
          }) => void
        },
      ) => {
        configuracion.initProgressCallback?.({
          progress: 43,
          timeElapsed: 120,
          text: 'Fetching param cache[12/38]: 950 MB fetched. 43% completed.',
        })
        return new Promise((resolve) => {
          terminarDescarga = () => resolve({})
        })
      },
    )

    const wrapper = await montar()
    await wrapper.find('#descargar-modelo').trigger('click')
    await wrapper.find('#confirmar-descarga').trigger('click')
    await flushPromises()

    const texto = wrapper.text()
    expect(texto).toContain('43%')
    expect(texto).toContain('950 MB')
    expect(texto).toContain('2.2 GB')
    expect(texto).toContain('Faltan unos 3 minutos')

    terminarDescarga?.()
    await flushPromises()
    expect(wrapper.find('#confirmar-descarga').exists()).toBe(false)
  })

  afterEach(() => {
    restaurarCoordinacion()
  })
})
