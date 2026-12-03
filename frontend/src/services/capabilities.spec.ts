import { describe, expect, it } from 'vitest'

import { sugerirModelo } from '@/services/capabilities'
import type { EngineModel } from '@/stores/model'

const MODELOS: EngineModel[] = [
  {
    key: 'modelo-pequeno',
    name: 'Modelo pequeno',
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
    key: 'modelo-recomendado',
    name: 'Modelo recomendado',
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
    key: 'modelo-supera-limite',
    name: 'Modelo grande',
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

describe('sugerirModelo', () => {
  it('suggests the smallest eligible model when reported VRAM is zero', () => {
    expect(sugerirModelo(MODELOS, 0)?.key).toBe('modelo-pequeno')
  })

  it('does not suggest models above the strict download limit', () => {
    expect(sugerirModelo(MODELOS, 10000)?.key).toBe('modelo-recomendado')
  })
})
