import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { fijarToken } from '@/api/cliente'
import { usePermisosStore } from '@/stores/permisos'

/**
 * Los permisos efectivos de la sesion.
 *
 * Los resuelve el backend en `GET /api/v1/permisos`: son los del rol que la
 * persona tiene en su organizacion activa. El frontend **no** los deduce del
 * nombre del rol ni de lo que la interfaz esconde: lo que se puede hacer lo
 * decide el backend (ADR-12, ADR-17).
 */

const PERMISOS = [
  'documentos.analizar',
  'documentos.ver',
  'organizacion.gestionar',
]

function envelope(cuerpo: unknown, estado: number): Response {
  return new Response(JSON.stringify(cuerpo), {
    status: estado,
    headers: { 'Content-Type': 'application/json' },
  })
}

function envelopePermisos(permisos: string[]): Response {
  return envelope(
    {
      success: true,
      message: 'Permisos consultados',
      data: { permisos },
      errors: null,
      timestamp: '2026-11-27T12:00:00Z',
    },
    200,
  )
}

function envelopeProhibido(): Response {
  return envelope(
    {
      success: false,
      message: 'Sin permiso',
      data: null,
      errors: [
        {
          codigo: 'prohibido',
          detalle: 'La cuenta esta desactivada y no puede hacer nada',
        },
      ],
      timestamp: '2026-11-27T12:00:00Z',
    },
    403,
  )
}

describe('store de permisos', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    // Un token vigente: el cliente HTTP no tiene que ir a buscarlo al SDK.
    fijarToken('token-de-prueba')
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    fijarToken(null)
  })

  it('carga los permisos efectivos de la sesion', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => envelopePermisos(PERMISOS)),
    )

    const permisos = usePermisosStore()
    await permisos.cargar()

    expect(permisos.permisos).toEqual(PERMISOS)
    expect(permisos.tiene('documentos.ver')).toBe(true)
    expect(permisos.tiene('auditoria.ver')).toBe(false)
  })

  it('si la API lo deniega, guarda el mensaje y no concede ningun permiso', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => envelopeProhibido()),
    )

    const permisos = usePermisosStore()
    await permisos.cargar()

    expect(permisos.error).toBe(
      'La cuenta esta desactivada y no puede hacer nada',
    )
    expect(permisos.tiene('documentos.ver')).toBe(false)
  })
})
