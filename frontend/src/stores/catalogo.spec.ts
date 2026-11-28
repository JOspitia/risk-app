import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { fijarToken } from '@/api/cliente'
import { useCatalogoStore } from '@/stores/catalogo'

/**
 * El catalogo de roles.
 *
 * Lo entrega `GET /api/v1/roles`, que exige `organizacion.gestionar`. Trae dos
 * cosas: los roles con los permisos que cada uno tiene, y los permisos
 * efectivos de quien pregunta.
 */

const ROLES = [
  {
    clave: 'admin',
    nombre: 'Administrador',
    descripcion: 'Administra la organizacion',
    is_system: true,
    permisos: ['documentos.ver', 'organizacion.gestionar'],
  },
  {
    clave: 'analista',
    nombre: 'Analista de Riesgos',
    descripcion: 'Analiza documentos',
    is_system: true,
    permisos: ['documentos.ver'],
  },
]

function envelope(cuerpo: unknown, estado: number): Response {
  return new Response(JSON.stringify(cuerpo), {
    status: estado,
    headers: { 'Content-Type': 'application/json' },
  })
}

function envelopeCatalogo(): Response {
  return envelope(
    {
      success: true,
      message: 'Catalogo consultado',
      data: {
        permisos_efectivos: ['documentos.ver', 'organizacion.gestionar'],
        roles: ROLES,
      },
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
          detalle: 'El permiso organizacion.gestionar es obligatorio',
        },
      ],
      timestamp: '2026-11-27T12:00:00Z',
    },
    403,
  )
}

describe('store del catalogo de roles', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    fijarToken('token-de-prueba')
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    fijarToken(null)
  })

  it('carga los roles del catalogo con los permisos de cada uno', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => envelopeCatalogo()),
    )

    const catalogo = useCatalogoStore()
    await catalogo.cargar()

    expect(catalogo.roles).toHaveLength(2)
    expect(catalogo.roles[0]?.clave).toBe('admin')
    expect(catalogo.roles[1]?.permisos).toEqual(['documentos.ver'])
    expect(catalogo.permisosEfectivos).toEqual([
      'documentos.ver',
      'organizacion.gestionar',
    ])
  })

  it('si la API lo deniega, guarda el mensaje y deja el catalogo vacio', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => envelopeProhibido()),
    )

    const catalogo = useCatalogoStore()
    await catalogo.cargar()

    expect(catalogo.error).toBe(
      'El permiso organizacion.gestionar es obligatorio',
    )
    expect(catalogo.roles).toEqual([])
  })
})
