import { describe, expect, it } from 'vitest'

import { sugerirModelo } from '@/services/capacidad'
import type { ModeloMotor } from '@/stores/motor'

const MODELOS: ModeloMotor[] = [
  {
    clave: 'modelo-pequeno',
    nombre: 'Modelo pequeno',
    ventana_contexto: 4096,
    vram_estimada_mb: 700,
    requiere_shader_f16: false,
    modo_thinking: false,
    recomendado_extraccion: false,
    nota: null,
    proveedor: 'webllm',
    estado: 'activo',
  },
  {
    clave: 'modelo-recomendado',
    nombre: 'Modelo recomendado',
    ventana_contexto: 4096,
    vram_estimada_mb: 2200,
    requiere_shader_f16: false,
    modo_thinking: false,
    recomendado_extraccion: true,
    nota: null,
    proveedor: 'webllm',
    estado: 'activo',
  },
  {
    clave: 'modelo-supera-limite',
    nombre: 'Modelo grande',
    ventana_contexto: 4096,
    vram_estimada_mb: 3400,
    requiere_shader_f16: false,
    modo_thinking: false,
    recomendado_extraccion: true,
    nota: null,
    proveedor: 'webllm',
    estado: 'activo',
  },
]

describe('sugerirModelo', () => {
  it('con VRAM reportada como cero sugiere el menor modelo elegible', () => {
    expect(sugerirModelo(MODELOS, 0)?.clave).toBe('modelo-pequeno')
  })

  it('no sugiere modelos por encima del limite estricto de descarga', () => {
    expect(sugerirModelo(MODELOS, 10000)?.clave).toBe('modelo-recomendado')
  })
})
