import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import ModelOnDevice from '@/components/ModelOnDevice.vue'
import type { EngineModel } from '@/stores/model'
import { simulateStorage } from '@/testing/mockStorage'
import { mockWebllmCoordination } from '@/testing/mockWebllmBrowser'

/**
 * Mock model.
 *
 * A real download is hundreds of megabytes, so the model and browser cache
 * are simulated here.
 */
const model = vi.hoisted(() => ({
  cached: new Set<string>(),
  create: vi.fn(),
  remove: vi.fn(),
  has: vi.fn(),
}))

vi.mock('@mlc-ai/web-llm', () => ({
  CreateWebWorkerMLCEngine: model.create,
  hasModelInCache: model.has,
  deleteModelAllInfoInCache: model.remove,
}))

const MODEL: EngineModel = {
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

const REASON =
  'This browser has no WebGPU, which the engine needs to run on this device. Chrome or Edge on a device with a compatible GPU has it.'
let restoreCoordination: () => void

async function mountComponent(compatible = true, modelProp = MODEL) {
  const wrapper = mount(ModelOnDevice, {
    props: {
      model: modelProp,
      compatible,
      reason: compatible ? null : REASON,
    },
  })
  await flushPromises()
  return wrapper
}

describe('ModelOnDevice', () => {
  beforeEach(() => {
    restoreCoordination = mockWebllmCoordination()
    setActivePinia(createPinia())
    model.cached.clear()
    model.create.mockReset()
    model.remove.mockReset()
    model.has.mockReset()
    model.has.mockImplementation(async (modelId: string) => model.cached.has(modelId))
    model.remove.mockResolvedValue(undefined)
    model.create.mockResolvedValue({})
  })

  afterEach(() => {
    restoreCoordination()
    vi.restoreAllMocks()
  })

  it('blocks analysis and does not offer a download when WebGPU is unavailable', async () => {
    // SP-01: the notice explains what is missing, why, and what to do; no download is offered.
    const wrapper = await mountComponent(false)

    expect(wrapper.text()).toContain('WebGPU')
    expect(wrapper.text()).toContain('Chrome or Edge')
    expect(wrapper.text()).toContain('WebGPU documentation')
    expect(wrapper.find('#download-model').exists()).toBe(false)
  })

  it('shows a cached model as ready when offline', async () => {
    // CA-11: with the model cached, local analysis works offline; there is
    // nothing to download.
    model.cached.add(MODEL.key)
    const wrapper = await mountComponent()

    expect(wrapper.text()).toContain('Ready')
    expect(wrapper.text()).toContain('without a connection')
    expect(wrapper.find('#download-model').exists()).toBe(false)
    expect(model.create).not.toHaveBeenCalled()
  })

  it('frees up space by removing the model from the cache', async () => {
    // CA-10.
    model.cached.add(MODEL.key)
    const wrapper = await mountComponent()

    await wrapper.find('#remove-model').trigger('click')
    await wrapper.find('#confirm-remove-model').trigger('click')
    await flushPromises()

    expect(model.remove).toHaveBeenCalledWith(MODEL.key)
    expect(wrapper.text()).toContain('Not downloaded')
  })

  it('downloads the model again after it has been manually removed', async () => {
    // SP-09: the model should be downloaded again on the next run.
    const wrapper = await mountComponent()

    expect(wrapper.find('#download-model').exists()).toBe(true)

    await wrapper.find('#download-model').trigger('click')
    await wrapper.find('#confirm-download').trigger('click')
    await flushPromises()

    expect(model.create).toHaveBeenCalledWith(
      expect.anything(),
      MODEL.key,
      expect.anything(),
    )
    expect(wrapper.text()).toContain('Ready')
  })

  it('downloads the model and shows a notice if the browser denies persistence', async () => {
    // SP-05: the model is downloaded, but its persistence is not guaranteed.
    const storage = simulateStorage({ persistenceGranted: false })

    const wrapper = await mountComponent()
    await wrapper.find('#download-model').trigger('click')
    await wrapper.find('#confirm-download').trigger('click')
    await flushPromises()

    expect(model.create).toHaveBeenCalled()
    expect(wrapper.text()).toContain('The browser did not confirm persistent storage')
    expect(wrapper.text()).toContain('while it stays in the cache you can use it without downloading it again')
    expect(wrapper.text()).toContain('may delete it if it needs space')
    expect(wrapper.text()).not.toContain('download it again next session')
    storage.restore()
  })

  it('blocks downloads for models larger than 3072 MB', async () => {
    const largeModel = { ...MODEL, estimated_vram_mb: 3400 }
    const wrapper = await mountComponent(true, largeModel)

    expect(wrapper.text()).toContain('exceeds the 3072 MB download limit')
    expect(wrapper.find('#download-model').exists()).toBe(false)
  })
})
