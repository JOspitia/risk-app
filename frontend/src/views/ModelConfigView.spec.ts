import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { EngineConfiguration, EngineModel } from '@/stores/model'

const modelStore = vi.hoisted(() => ({
  configuration: null as EngineConfiguration | null,
  organizationConfiguration: null as EngineConfiguration | null,
  models: [] as EngineModel[],
  loaded: true,loading: false,
  error: null as string | null,
  load: vi.fn(async () => {}),
  loadOrganization: vi.fn(async () => {}),
  save: vi.fn(async () => ({
    ok: true as const,
    message: 'Engine configuration saved',
    configuration: null,
  })),
  deletePersonal: vi.fn(async () => ({
    ok: true as const,
    message: 'Personal configuration removed',
    configuration: null,
  })),
}))

vi.mock('@/stores/model', () => ({
  useModelStore: () => modelStore,
}))

const permissions = vi.hoisted(() => ({
  granted: ['model_configuration.view'] as string[],
}))

vi.mock('@/stores/permissions', () => ({
  usePermissionsStore: () => ({
    get permissions() {
      return permissions.granted
    },
    has: (permission: string) => permissions.granted.includes(permission),
  }),
}))

/**
 * Device capability.
 *
 * WebGPU is unavailable in the test browser, so these tests verify how the
 * screen responds to the reported capability.
 */
const capabilities = vi.hoisted(() => ({
  capabilities: null as {
    webgpu: boolean
    estimated_vram_mb: number | null
    reason: string | null
  } | null,
  space: null as { quotaMb: number; freeMb: number } | null,
  isDetecting: false,
  compatible: true,
  reason: null as string | null,
  estimatedVramMb: 4000 as number | null,
  detect: vi.fn(async () => {}),
}))

vi.mock('@/stores/capabilities', () => ({
  useCapabilitiesStore: () => capabilities,
}))

/**
 * A simulated model.
 *
 * Real downloads are hundreds of megabytes, so the model and browser cache are
 * simulated here.
 */
const webllm = vi.hoisted(() => ({
  inCache: new Set<string>(),
  create: vi.fn(),
  remove: vi.fn(),
  has: vi.fn(),
}))

vi.mock('@mlc-ai/web-llm', () => ({
  CreateWebWorkerMLCEngine: webllm.create,
  hasModelInCache: webllm.has,
  deleteModelAllInfoInCache: webllm.remove,
}))

import ModelConfigView from '@/views/ModelConfigView.vue'
import { simulateStorage } from '@/testing/mockStorage'
import { mockWebllmCoordination } from '@/testing/mockWebllmBrowser'

const LIGHT_MODEL = 'gemma3-1b-it-q4f16_1-MLC'
const BALANCED_MODEL = 'Llama-3.2-3B-Instruct-q4f16_1-MLC'
const HEAVY_MODEL = 'Qwen3-4B-q4f16_1-MLC'
let restoreCoordination: () => void

const MODELS: EngineModel[] = [
  {
    key: LIGHT_MODEL,
    name: 'Gemma 3 1B',
    context_window: 4096,
    estimated_vram_mb: 711,
    requires_shader_f16: false,
    thinking_mode: false,
    recommended_for_extraction: false,
    note: 'The lightest model with useful capabilities',
    provider: 'webllm',
    status: 'active',
  },
  {
    key: BALANCED_MODEL,
    name: 'Llama 3.2 3B',
    context_window: 4096,
    estimated_vram_mb: 2200,
    requires_shader_f16: false,
    thinking_mode: false,
    recommended_for_extraction: true,
    note: 'Good balance of capabilities and VRAM',
    provider: 'webllm',
    status: 'active',
  },
  {
    key: HEAVY_MODEL,
    name: 'Qwen3 4B',
    context_window: 4096,
    estimated_vram_mb: 3400,
    requires_shader_f16: false,
    thinking_mode: true,
    recommended_for_extraction: false,
    note: 'Thinking mode reduces performance',
    provider: 'webllm',
    status: 'active',
  },
]

function configurationOf(model: string): EngineConfiguration {
  return {
    model: model,
    model_source: 'user',
    execution_mode: 'browser_local',
    context_window: 4096,
    chunk_size_pages: 3,
    chunk_size_pages_derived: true,
    overlap_pages: 1,
    temperature: 0.1,
    model_available: true,
    suggested_model: BALANCED_MODEL,
    can_use_suggested: true,
  }
}

async function mountView() {
  const wrapper = mount(ModelConfigView)
  await flushPromises()
  return wrapper
}

describe('ModelConfigView', () => {
  beforeEach(() => {
    restoreCoordination = mockWebllmCoordination()
    setActivePinia(createPinia())
    modelStore.configuration = configurationOf(LIGHT_MODEL)
    modelStore.organizationConfiguration = null
    modelStore.models = [...MODELS]
    modelStore.loaded = true
    modelStore.loading = false
    modelStore.error = null
    modelStore.load.mockClear()
    modelStore.loadOrganization.mockClear()
    modelStore.save.mockClear()
    modelStore.deletePersonal.mockClear()
    permissions.granted = ['model_configuration.view']
    capabilities.capabilities = { webgpu: true, estimated_vram_mb: 4000, reason: null }
    capabilities.space = { quotaMb: 102400, freeMb: 101376 }
    capabilities.isDetecting = false
    capabilities.compatible = true
    capabilities.reason = null
    capabilities.estimatedVramMb = 4000
    capabilities.detect.mockClear()
    webllm.inCache.clear()
    webllm.create.mockReset()
    webllm.remove.mockReset()
    webllm.has.mockReset()
    webllm.has.mockImplementation(
      async (modelId: string) => webllm.inCache.has(modelId),
    )
    webllm.remove.mockResolvedValue(undefined)
    webllm.create.mockResolvedValue({})
  })

  it('suggests a device model without applying it automatically', async () => {
    // CA-06: the suggestion is displayed, but the user decides.
    const wrapper = await mountView()

    expect(wrapper.text()).toContain('Use this model')
    expect(wrapper.text()).toContain('Llama 3.2 3B')
    // Nothing was saved: the suggestion is not applied automatically.
    expect(modelStore.save).not.toHaveBeenCalled()

    // Selecting it also does not save; it only updates the selection.
    await wrapper.find('#use-suggested').trigger('click')
    await flushPromises()

    expect((wrapper.find('#model').element as HTMLSelectElement).value).toBe(
      BALANCED_MODEL,
    )
    expect(modelStore.save).not.toHaveBeenCalled()
  })

  it('keeps a saved model above the limit visible and requires a replacement', async () => {
    modelStore.configuration = configurationOf(HEAVY_MODEL)

    const wrapper = await mountView()
    const heavyOption = wrapper.find(`#model option[value="${HEAVY_MODEL}"]`)

    expect(heavyOption.exists()).toBe(true)
    expect(heavyOption.text()).toContain('exceeds the 3072 MB limit')
    expect(wrapper.text()).toContain('The saved model exceeds the')
    expect(wrapper.find('#save-configuration').attributes('disabled')).toBeDefined()

    await wrapper.find('#model').setValue(BALANCED_MODEL)
    expect(wrapper.find('#save-configuration').attributes('disabled')).toBeUndefined()
  })

  it('warns with the memory estimate without blocking save', async () => {
    // CA-07 and SP-03: show the estimate but allow saving.
    capabilities.estimatedVramMb = 1000
    modelStore.configuration = configurationOf(BALANCED_MODEL)

    const wrapper = await mountView()

    expect(wrapper.text()).toContain('needs 2200 MB of VRAM')
    expect(wrapper.text()).toContain('the device reports 1000 MB')
    // An estimated device mismatch does not block saving.
    expect(wrapper.find('#save-configuration').attributes('disabled')).toBeUndefined()
  })

  it('offers organization scope only to users with the edit permission', async () => {
    // SP-01: only users with `model_configuration.edit` can edit team policy.
    const withoutPermission = await mountView()
    const optionsWithoutPermission = withoutPermission.findAll('#scope option')
    expect(optionsWithoutPermission).toHaveLength(1)
    expect(optionsWithoutPermission[0]?.text()).toBe('My configuration')
    expect((withoutPermission.find('#scope').element as HTMLSelectElement).value).toBe('user')

    permissions.granted = ['model_configuration.view', 'model_configuration.edit']
    const withPermission = await mountView()
    const optionsWithPermission = withPermission.findAll('#scope option')
    expect(optionsWithPermission).toHaveLength(2)
    expect(optionsWithPermission[1]?.text()).toBe('Organization policy')
    expect((withPermission.find('#scope').element as HTMLSelectElement).value).toBe('user')
  })

  it('requires explicit confirmation before saving the external test provider', async () => {
    const externalTestModel: EngineModel = {
      key: 'deepseek-chat',
      name: 'DeepSeek Chat (cloud test)',
      context_window: 65536,
      estimated_vram_mb: 0,
      requires_shader_f16: false,
      thinking_mode: false,
      recommended_for_extraction: false,
      note: 'Cloud provider',
      provider: 'deepseek',
      status: 'active',
    }
    modelStore.models = [...MODELS, externalTestModel]
    const wrapper = await mountView()

    await wrapper.find('#model').setValue(externalTestModel.key)
    expect(wrapper.text()).toContain('Use synthetic or non-confidential documents only')
    await wrapper.find('#save-configuration').trigger('click')

    expect(wrapper.text()).toContain('Send document text to DeepSeek?')
    expect(wrapper.text()).toContain('Continue only with synthetic or non-confidential data')
    expect(modelStore.save).not.toHaveBeenCalled()

    const confirmButton = wrapper.findAll('button')
      .find((button) => button.text().includes('I understand; enable DeepSeek'))
    expect(confirmButton).toBeDefined()
    await confirmButton?.trigger('click')
    await flushPromises()

    expect(modelStore.save).toHaveBeenCalledOnce()
  })

  it('requests persistent storage from the download click handler', async () => {
    // CA-04: `navigator.storage.persist()` is called from the download button,
    // not while the page loads.
    const storage = simulateStorage()
    modelStore.configuration = configurationOf(BALANCED_MODEL)

    const wrapper = await mountView()
    await flushPromises()

    // Do not request persistent storage on page load, before user interaction.
    expect(storage.persistCalls).toBe(0)

    await wrapper.find('#download-model').trigger('click')
    await wrapper.find('#confirm-download').trigger('click')
    await flushPromises()

    expect(storage.persistCalls).toBe(1)
    storage.restore()
  })

  it('shows download percentage, bytes, and remaining time', async () => {
    // CA-05: all three progress values are visible.
    modelStore.configuration = configurationOf(BALANCED_MODEL)
    let finishDownload: (() => void) | undefined
    webllm.create.mockImplementation(
      async (
        _worker: Worker,
        _modelId: string,
        configuration: {
          initProgressCallback?: (report: {
            progress: number
            timeElapsed: number
            text: string
          }) => void
        },
      ) => {
        configuration.initProgressCallback?.({
          progress: 43,
          timeElapsed: 120,
          text: 'Fetching param cache[12/38]: 950 MB fetched. 43% completed.',
        })
        return new Promise((resolve) => {
          finishDownload = () => resolve({})
        })
      },
    )

    const wrapper = await mountView()
    await wrapper.find('#download-model').trigger('click')
    await wrapper.find('#confirm-download').trigger('click')
    await flushPromises()

    const text = wrapper.text()
    expect(text).toContain('43%')
    expect(text).toContain('950 MB')
    expect(text).toContain('2.2 GB')
    expect(text).toContain('about 3 minutes remaining')

    finishDownload?.()
    await flushPromises()
    expect(wrapper.find('#confirm-download').exists()).toBe(false)
  })

  afterEach(() => {
    restoreCoordination()
  })
})
