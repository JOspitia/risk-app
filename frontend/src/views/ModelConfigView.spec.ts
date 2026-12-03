import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { EngineConfiguration, EngineModel } from '@/stores/model'

const modelo = vi.hoisted(() => ({
  configuracion: null as EngineConfiguration | null,
  configuracionDeOrganizacion: null as EngineConfiguration | null,
  modelos: [] as EngineModel[],
  cargados: true,loading: false,
  error: null as string | null,
  cargar: vi.fn(async () => {}),
  cargarDeOrganizacion: vi.fn(async () => {}),
  guardar: vi.fn(async () => ({
    ok: true as const,
    message: 'Engine configuration saved',
    configuracion: null,
  })),
  borrarPersonal: vi.fn(async () => ({
    ok: true as const,
    message: 'Personal configuration removed',
    configuracion: null,
  })),
}))

vi.mock('@/stores/model', () => ({
  useModelStore: () => modelo,
}))

const permissions = vi.hoisted(() => ({
  concedidos: ['model_configuration.view'] as string[],
}))

vi.mock('@/stores/permissions', () => ({
  usePermissionsStore: () => ({
    get permissions() {
      return permissions.concedidos
    },
    has: (permission: string) => permissions.concedidos.includes(permission),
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
    vram_estimada_mb: number | null
    motivo: string | null
  } | null,
  espacio: null as { cuotaMb: number; libreMb: number } | null,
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

import ModelConfigView from '@/views/ModelConfigView.vue'
import { simularAlmacenamiento } from '@/testing/mockStorage'
import { mockWebllmCoordination } from '@/testing/mockWebllmBrowser'

const MODELO_LIGERO = 'gemma3-1b-it-q4f16_1-MLC'
const MODELO_EQUILIBRIO = 'Llama-3.2-3B-Instruct-q4f16_1-MLC'
const MODELO_PESADO = 'Qwen3-4B-q4f16_1-MLC'
let restaurarCoordinacion: () => void

const MODELOS: EngineModel[] = [
  {
    key: MODELO_LIGERO,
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
    key: MODELO_EQUILIBRIO,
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
    key: MODELO_PESADO,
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

function configuracionDe(modelo: string): EngineConfiguration {
  return {
    model: modelo,
    model_source: 'user',
    execution_mode: 'browser_local',
    context_window: 4096,
    chunk_size_pages: 3,
    chunk_size_pages_derived: true,
    overlap_pages: 1,
    temperature: 0.1,
    model_available: true,
    suggested_model: MODELO_EQUILIBRIO,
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
    restaurarCoordinacion = mockWebllmCoordination()
    setActivePinia(createPinia())
    modelo.configuracion = configuracionDe(MODELO_LIGERO)
    modelo.configuracionDeOrganizacion = null
    modelo.modelos = [...MODELOS]
    modelo.cargados = true
    modelo.loading = false
    modelo.error = null
    modelo.cargar.mockClear()
    modelo.cargarDeOrganizacion.mockClear()
    modelo.guardar.mockClear()
    modelo.borrarPersonal.mockClear()
    permissions.concedidos = ['model_configuration.view']
    capabilities.capabilities = { webgpu: true, vram_estimada_mb: 4000, motivo: null }
    capabilities.espacio = { cuotaMb: 102400, libreMb: 101376 }
    capabilities.isDetecting = false
    capabilities.compatible = true
    capabilities.reason = null
    capabilities.estimatedVramMb = 4000
    capabilities.detect.mockClear()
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

  it('suggests a device model without applying it automatically', async () => {
    // CA-06: the suggestion is displayed, but the user decides.
    const wrapper = await mountView()

    expect(wrapper.text()).toContain('Use this model')
    expect(wrapper.text()).toContain('Llama 3.2 3B')
    // Nothing was saved: the suggestion is not applied automatically.
    expect(modelo.guardar).not.toHaveBeenCalled()

    // Selecting it also does not save; it only updates the selection.
    await wrapper.find('#usar-sugerido').trigger('click')
    await flushPromises()

    expect((wrapper.find('#modelo').element as HTMLSelectElement).value).toBe(
      MODELO_EQUILIBRIO,
    )
    expect(modelo.guardar).not.toHaveBeenCalled()
  })

  it('keeps a saved model above the limit visible and requires a replacement', async () => {
    modelo.configuracion = configuracionDe(MODELO_PESADO)

    const wrapper = await mountView()
    const opcionPesada = wrapper.find(`#modelo option[value="${MODELO_PESADO}"]`)

    expect(opcionPesada.exists()).toBe(true)
    expect(opcionPesada.text()).toContain('exceeds the 3072 MB limit')
    expect(wrapper.text()).toContain('The saved model exceeds the')
    expect(wrapper.find('#guardar-configuracion').attributes('disabled')).toBeDefined()

    await wrapper.find('#modelo').setValue(MODELO_EQUILIBRIO)
    expect(wrapper.find('#guardar-configuracion').attributes('disabled')).toBeUndefined()
  })

  it('warns with the memory estimate without blocking save', async () => {
    // CA-07 and SP-03: show the estimate but allow saving.
    capabilities.estimatedVramMb = 1000
    modelo.configuracion = configuracionDe(MODELO_EQUILIBRIO)

    const wrapper = await mountView()

    expect(wrapper.text()).toContain('needs 2200 MB of VRAM')
    expect(wrapper.text()).toContain('the device reports 1000 MB')
    // An estimated device mismatch does not block saving.
    expect(wrapper.find('#guardar-configuracion').attributes('disabled')).toBeUndefined()
  })

  it('offers organization scope only to users with the edit permission', async () => {
    // SP-01: only users with `model_configuration.edit` can edit team policy.
    const withoutPermission = await mountView()
    const optionsWithoutPermission = withoutPermission.findAll('#ambito option')
    expect(optionsWithoutPermission).toHaveLength(1)
    expect(optionsWithoutPermission[0]?.text()).toBe('My configuration')
    expect((withoutPermission.find('#ambito').element as HTMLSelectElement).value).toBe('usuario')

    permissions.concedidos = ['model_configuration.view', 'model_configuration.edit']
    const withPermission = await mountView()
    const optionsWithPermission = withPermission.findAll('#ambito option')
    expect(optionsWithPermission).toHaveLength(2)
    expect(optionsWithPermission[1]?.text()).toBe('Organization policy')
    expect((withPermission.find('#ambito').element as HTMLSelectElement).value).toBe('usuario')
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
    modelo.modelos = [...MODELOS, externalTestModel]
    const wrapper = await mountView()

    await wrapper.find('#modelo').setValue(externalTestModel.key)
    expect(wrapper.text()).toContain('Use synthetic or non-confidential documents only')
    await wrapper.find('#guardar-configuracion').trigger('click')

    expect(wrapper.text()).toContain('Send document text to DeepSeek?')
    expect(wrapper.text()).toContain('Continue only with synthetic or non-confidential data')
    expect(modelo.guardar).not.toHaveBeenCalled()

    const confirmButton = wrapper.findAll('button')
      .find((button) => button.text().includes('I understand; enable DeepSeek'))
    expect(confirmButton).toBeDefined()
    await confirmButton?.trigger('click')
    await flushPromises()

    expect(modelo.guardar).toHaveBeenCalledOnce()
  })

  it('requests persistent storage from the download click handler', async () => {
    // CA-04: `navigator.storage.persist()` is called from the download button,
    // not while the page loads.
    const storage = simularAlmacenamiento()
    modelo.configuracion = configuracionDe(MODELO_EQUILIBRIO)

    const wrapper = await mountView()
    await flushPromises()

    // Do not request persistent storage on page load, before user interaction.
    expect(storage.llamadasPersist).toBe(0)

    await wrapper.find('#descargar-modelo').trigger('click')
    await wrapper.find('#confirmar-descarga').trigger('click')
    await flushPromises()

    expect(storage.llamadasPersist).toBe(1)
    storage.restaurar()
  })

  it('shows download percentage, bytes, and remaining time', async () => {
    // CA-05: all three progress values are visible.
    modelo.configuracion = configuracionDe(MODELO_EQUILIBRIO)
    let finishDownload: (() => void) | undefined
    webllm.crear.mockImplementation(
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
    await wrapper.find('#descargar-modelo').trigger('click')
    await wrapper.find('#confirmar-descarga').trigger('click')
    await flushPromises()

    const text = wrapper.text()
    expect(text).toContain('43%')
    expect(text).toContain('950 MB')
    expect(text).toContain('2.2 GB')
    expect(text).toContain('about 3 minutes remaining')

    finishDownload?.()
    await flushPromises()
    expect(wrapper.find('#confirmar-descarga').exists()).toBe(false)
  })

  afterEach(() => {
    restaurarCoordinacion()
  })
})
