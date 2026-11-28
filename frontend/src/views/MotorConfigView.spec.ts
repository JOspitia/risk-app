import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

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
    mensaje: 'Configuracion del motor guardada',
    configuracion: null,
  })),
  borrarPersonal: vi.fn(async () => ({
    ok: true as const,
    mensaje: 'Configuracion personal borrada',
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
 * La deteccion de la capacidad se sustituye: WebGPU no existe en el
 * navegador de pruebas. **La logica de la sugerencia y de la advertencia es
 * la de verdad**: solo se cambia de donde sale la cifra del equipo.
 */
const capacidad = vi.hoisted(() => ({
  vram: 4000,
}))

vi.mock('@/services/capacidad', async (importOriginal) => {
  const original = await importOriginal<typeof import('@/services/capacidad')>()
  return {
    ...original,
    detectarCapacidad: vi.fn(async () => ({
      webgpu: true,
      vram_estimada_mb: capacidad.vram,
      motivo: null,
    })),
  }
})

import MotorConfigView from '@/views/MotorConfigView.vue'

const MODELO_LIGERO = 'gemma3-1b-it-q4f16_1-MLC'
const MODELO_EQUILIBRIO = 'Llama-3.2-3B-Instruct-q4f16_1-MLC'
const MODELO_PESADO = 'Qwen3-4B-q4f16_1-MLC'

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
    capacidad.vram = 4000
  })

  it('sugiere el modelo del equipo y no lo aplica solo', async () => {
    // CA-06: la sugerencia se muestra, pero la persona decide.
    const wrapper = await montar()

    expect(wrapper.text()).toContain('Usar este modelo')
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

  it('advierte con la cifra cuando el modelo no cabe en el equipo', async () => {
    // CA-07 y SP-03: la advertencia lleva la cifra, y el guardado no falla.
    capacidad.vram = 1000
    motor.configuracion = configuracionDe(MODELO_EQUILIBRIO)

    const wrapper = await montar()

    expect(wrapper.text()).toContain('necesita 2200 MB de VRAM')
    expect(wrapper.text()).toContain('el equipo reporta 1000 MB')
    // El modelo que no cabe no bloquea el guardado: la deteccion es
    // aproximada.
    expect(wrapper.find('#guardar-configuracion').attributes('disabled')).toBeUndefined()
  })

  it('el ambito de la organizacion solo se ofrece con el permiso', async () => {
    // SP-01: la politica del equipo la edita quien tenga `configuracion.editar`.
    const sinPermiso = await montar()
    const opcionesSinPermiso = sinPermiso.findAll('#ambito option')
    expect(opcionesSinPermiso).toHaveLength(1)
    expect(opcionesSinPermiso[0]?.text()).toBe('Mi configuracion')

    permisos.concedidos = ['configuracion.ver', 'configuracion.editar']
    const conPermiso = await montar()
    const opcionesConPermiso = conPermiso.findAll('#ambito option')
    expect(opcionesConPermiso).toHaveLength(2)
    expect(opcionesConPermiso[1]?.text()).toBe('La de la organizacion')
  })
})
