import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import ModelOnDevice from '@/components/ModelOnDevice.vue'
import type { EngineModel } from '@/stores/model'
import { simularAlmacenamiento } from '@/testing/mockStorage'
import { mockWebllmCoordination } from '@/testing/mockWebllmBrowser'

/**
 * Mock model.
 *
 * A real download is hundreds of megabytes, so the model and browser cache
 * are simulated here.
 */
const model = vi.hoisted(() => ({
  enCache: new Set<string>(),
  crear: vi.fn(),
  borrar: vi.fn(),
  tiene: vi.fn(),
}))

vi.mock('@mlc-ai/web-llm', () => ({
  CreateWebWorkerMLCEngine: model.crear,
  hasModelInCache: model.tiene,
  deleteModelAllInfoInCache: model.borrar,
}))

const MODELO: EngineModel = {
  key: 'Llama-3.2-3B-Instruct-q4f16_1-MLC',
  name: 'Llama 3.2 3B',
  context_window: 4096,
  estimated_vram_mb: 2200,
  requires_shader_f16: false,
  thinking_mode: false,
  recommended_for_extraction: true,
  note: 'Good balance of capabilities and VRAM',
  provider: 'webllm',
  status: 'active',
}

const MOTIVO =
  'This browser has no WebGPU, which the engine needs to run on this device. Chrome or Edge on a device with a compatible GPU has it.'
let restaurarCoordinacion: () => void

async function montar(compatible = true, modelo = MODELO) {
  const wrapper = mount(ModelOnDevice, {
    props: {
      modelo,
      compatible,
      motivo: compatible ? null : MOTIVO,
    },
  })
  await flushPromises()
  return wrapper
}

describe('ModelOnDevice', () => {
  beforeEach(() => {
    restaurarCoordinacion = mockWebllmCoordination()
    setActivePinia(createPinia())
    model.enCache.clear()
    model.crear.mockReset()
    model.borrar.mockReset()
    model.tiene.mockReset()
    model.tiene.mockImplementation(async (modeloId: string) => model.enCache.has(modeloId))
    model.borrar.mockResolvedValue(undefined)
    model.crear.mockResolvedValue({})
  })

  afterEach(() => {
    restaurarCoordinacion()
    vi.restoreAllMocks()
  })

  it('blocks analysis and does not offer a download when WebGPU is unavailable', async () => {
    // SP-01: the notice explains what is missing, why, and what to do; no download is offered.
    const wrapper = await montar(false)

    expect(wrapper.text()).toContain('WebGPU')
    expect(wrapper.text()).toContain('Chrome or Edge')
    expect(wrapper.text()).toContain('WebGPU documentation')
    expect(wrapper.find('#descargar-modelo').exists()).toBe(false)
  })

  it('shows a cached model as ready when offline', async () => {
    // CA-11: with the model cached, local analysis works offline; there is
    // nothing to download.
    model.enCache.add(MODELO.key)
    const wrapper = await montar()

    expect(wrapper.text()).toContain('Ready')
    expect(wrapper.text()).toContain('without a connection')
    expect(wrapper.find('#descargar-modelo').exists()).toBe(false)
    expect(model.crear).not.toHaveBeenCalled()
  })

  it('frees up space by removing the model from the cache', async () => {
    // CA-10.
    model.enCache.add(MODELO.key)
    const wrapper = await montar()

    await wrapper.find('#borrar-modelo').trigger('click')
    await wrapper.find('#confirmar-borrar-modelo').trigger('click')
    await flushPromises()

    expect(model.borrar).toHaveBeenCalledWith(MODELO.key)
    expect(wrapper.text()).toContain('Not downloaded')
  })

  it('downloads the model again after it has been manually removed', async () => {
    // SP-09: the model should be downloaded again on the next run.
    const wrapper = await montar()

    expect(wrapper.find('#descargar-modelo').exists()).toBe(true)

    await wrapper.find('#descargar-modelo').trigger('click')
    await wrapper.find('#confirmar-descarga').trigger('click')
    await flushPromises()

    expect(model.crear).toHaveBeenCalledWith(
      expect.anything(),
      MODELO.key,
      expect.anything(),
    )
    expect(wrapper.text()).toContain('Ready')
  })

  it('downloads the model and shows a notice if the browser denies persistence', async () => {
    // SP-05: the model is downloaded, but its persistence is not guaranteed.
    const storage = simularAlmacenamiento({ persistenciasConcedidas: false })

    const wrapper = await montar()
    await wrapper.find('#descargar-modelo').trigger('click')
    await wrapper.find('#confirmar-descarga').trigger('click')
    await flushPromises()

    expect(model.crear).toHaveBeenCalled()
    expect(wrapper.text()).toContain('The browser did not confirm persistent storage')
    expect(wrapper.text()).toContain('while it stays in the cache you can use it without downloading it again')
    expect(wrapper.text()).toContain('may delete it if it needs space')
    expect(wrapper.text()).not.toContain('download it again next session')
    storage.restaurar()
  })

  it('blocks downloads for models larger than 3072 MB', async () => {
    const modeloGrande = { ...MODELO, estimated_vram_mb: 3400 }
    const wrapper = await montar(true, modeloGrande)

    expect(wrapper.text()).toContain('exceeds the 3072 MB download limit')
    expect(wrapper.find('#descargar-modelo').exists()).toBe(false)
  })
})
