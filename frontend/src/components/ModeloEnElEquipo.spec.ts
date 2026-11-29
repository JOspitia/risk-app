import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import ModeloEnElEquipo from '@/components/ModeloEnElEquipo.vue'
import type { ModeloMotor } from '@/stores/motor'
import { simularAlmacenamiento } from '@/testing/almacenamientoSimulado'
import { simularCoordinacionWebllm } from '@/testing/webllmNavegadorSimulado'

/**
 * El motor, simulado.
 *
 * La descarga real son cientos de megabytes: aqui se simula el motor y la
 * cache del navegador.
 */
const motor = vi.hoisted(() => ({
  enCache: new Set<string>(),
  crear: vi.fn(),
  borrar: vi.fn(),
  tiene: vi.fn(),
}))

vi.mock('@mlc-ai/web-llm', () => ({
  CreateWebWorkerMLCEngine: motor.crear,
  hasModelInCache: motor.tiene,
  deleteModelAllInfoInCache: motor.borrar,
}))

const MODELO: ModeloMotor = {
  clave: 'Llama-3.2-3B-Instruct-q4f16_1-MLC',
  nombre: 'Llama 3.2 3B',
  ventana_contexto: 4096,
  vram_estimada_mb: 2200,
  requiere_shader_f16: false,
  modo_thinking: false,
  recomendado_extraccion: true,
  nota: 'Buen equilibrio capacidad / VRAM',
}

const MOTIVO =
  'Este navegador no tiene WebGPU, que es lo que el motor necesita para correr en el equipo. Chrome o Edge en un equipo con GPU compatible lo tienen.'
let restaurarCoordinacion: () => void

async function montar(compatible = true, modelo = MODELO) {
  const wrapper = mount(ModeloEnElEquipo, {
    props: {
      modelo,
      compatible,
      motivo: compatible ? null : MOTIVO,
    },
  })
  await flushPromises()
  return wrapper
}

describe('ModeloEnElEquipo', () => {
  beforeEach(() => {
    restaurarCoordinacion = simularCoordinacionWebllm()
    setActivePinia(createPinia())
    motor.enCache.clear()
    motor.crear.mockReset()
    motor.borrar.mockReset()
    motor.tiene.mockReset()
    motor.tiene.mockImplementation(async (modeloId: string) => motor.enCache.has(modeloId))
    motor.borrar.mockResolvedValue(undefined)
    motor.crear.mockResolvedValue({})
  })

  afterEach(() => {
    restaurarCoordinacion()
    vi.restoreAllMocks()
  })

  it('sin WebGPU el analisis queda bloqueado y no se ofrece la descarga', async () => {
    // SP-01: el aviso dice que falta, por que y que hacer, y la descarga no
    // se ofrece.
    const wrapper = await montar(false)

    expect(wrapper.text()).toContain('WebGPU')
    expect(wrapper.text()).toContain('Chrome o Edge')
    expect(wrapper.text()).toContain('Documentacion de WebGPU')
    expect(wrapper.find('#descargar-modelo').exists()).toBe(false)
  })

  it('sin conexion, el modelo que ya esta en la cache se muestra como listo', async () => {
    // CA-11: con el modelo en la cache, el analisis local funciona sin
    // conexion: no hay nada que descargar.
    motor.enCache.add(MODELO.clave)
    const wrapper = await montar()

    expect(wrapper.text()).toContain('Listo')
    expect(wrapper.text()).toContain('sin conexion')
    expect(wrapper.find('#descargar-modelo').exists()).toBe(false)
    expect(motor.crear).not.toHaveBeenCalled()
  })

  it('se puede liberar espacio: borrar el modelo limpia la cache', async () => {
    // CA-10.
    motor.enCache.add(MODELO.clave)
    const wrapper = await montar()

    await wrapper.find('#borrar-modelo').trigger('click')
    await wrapper.find('#confirmar-borrar-modelo').trigger('click')
    await flushPromises()

    expect(motor.borrar).toHaveBeenCalledWith(MODELO.clave)
    expect(wrapper.text()).toContain('No descargado')
  })

  it('un modelo borrado a mano se vuelve a descargar', async () => {
    // SP-09: el comportamiento correcto es que la siguiente ejecucion lo
    // descargue otra vez.
    const wrapper = await montar()

    expect(wrapper.find('#descargar-modelo').exists()).toBe(true)

    await wrapper.find('#descargar-modelo').trigger('click')
    await wrapper.find('#confirmar-descarga').trigger('click')
    await flushPromises()

    expect(motor.crear).toHaveBeenCalledWith(
      expect.anything(),
      MODELO.clave,
      expect.anything(),
    )
    expect(wrapper.text()).toContain('Listo')
  })

  it('si el navegador deniega la persistencia, el modelo se descarga igual y se avisa', async () => {
    // SP-05: el modelo se descarga igual, pero no se garantiza que sobreviva.
    const almacenamiento = simularAlmacenamiento({ persistenciasConcedidas: false })

    const wrapper = await montar()
    await wrapper.find('#descargar-modelo').trigger('click')
    await wrapper.find('#confirmar-descarga').trigger('click')
    await flushPromises()

    expect(motor.crear).toHaveBeenCalled()
    expect(wrapper.text()).toContain('El navegador no confirmó el almacenamiento persistente')
    expect(wrapper.text()).toContain('si sigue en la caché, podrás usarlo sin descargarlo de nuevo')
    expect(wrapper.text()).toContain('podría eliminarlo si necesita espacio')
    expect(wrapper.text()).not.toContain('habrá que descargarlo otra vez en la próxima sesión')
    almacenamiento.restaurar()
  })

  it('bloquea la descarga de un modelo que supera los 3072 MB', async () => {
    const modeloGrande = { ...MODELO, vram_estimada_mb: 3400 }
    const wrapper = await montar(true, modeloGrande)

    expect(wrapper.text()).toContain('supera el limite de descarga de 3072 MB')
    expect(wrapper.find('#descargar-modelo').exists()).toBe(false)
  })
})
