import { describe, expect, it } from 'vitest'

import { suggestModel } from '@/services/capabilities'
import type { EngineModel } from '@/stores/model'

const MODELS: EngineModel[] = [
  {
    key: 'small-model',
    name: 'Small model',
    context_window: 4096,
    estimated_vram_mb: 700,
    requires_shader_f16: false,
    thinking_mode: false,
    recommended_for_extraction: false,
    note: null,
    provider: 'webllm',
    status: 'active',
  },
  {
    key: 'recommended-model',
    name: 'Recommended model',
    context_window: 4096,
    estimated_vram_mb: 2200,
    requires_shader_f16: false,
    thinking_mode: false,
    recommended_for_extraction: true,
    note: null,
    provider: 'webllm',
    status: 'active',
  },
  {
    key: 'model-above-limit',
    name: 'Large model',
    context_window: 4096,
    estimated_vram_mb: 3400,
    requires_shader_f16: false,
    thinking_mode: false,
    recommended_for_extraction: true,
    note: null,
    provider: 'webllm',
    status: 'active',
  },
]

describe('suggestModel', () => {
  it('suggests the smallest eligible model when reported VRAM is zero', () => {
    expect(suggestModel(MODELS, 0)?.key).toBe('small-model')
  })

  it('does not suggest models above the strict download limit', () => {
    expect(suggestModel(MODELS, 10000)?.key).toBe('recommended-model')
  })
})
