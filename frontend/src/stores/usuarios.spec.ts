import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { fijarToken } from '@/api/cliente'
import { useUsuariosStore } from '@/stores/usuarios'

/**
 * Los usuarios de la organizacion (HU-03).
 *
 * Lo que se comprueba aqui es el **contrato con la API**: que se pide lo que
 * corresponde y que la respuesta se traduce al resultado que la vista
 * entiende. Lo que se ve en pantalla se comprueba en la prueba de la vista.
 */

const USUARIO = {
  id: 'b21e0000-0000-0000-0000-000000000000',
  nombres: 'Luis',
  apellido_1: 'Ramirez',
  apellido_2: 'Osorio',
  display_name: 'Luis Ramirez Osorio',
  correo: 'luis@ejemplo.com',
  rol: 'analista',
  organizacion_id: 'c41a0000-0000-0000-0000-000000000000',
  debe_cambiar_contrasena: true,
  activo: true,
}

const ORGANIZACION = 'c41a0000-0000-0000-0000-000000000000'

const DATOS_ALTA = {
  nombres: 'Luis',
  apellido_1: 'Ramirez',
  apellido_2: '',
  correo: 'luis@ejemplo.com',
  rol: 'analista',
  organizacion_id: ORGANIZACION,
}

function envelope(cuerpo: unknown, estado: number): Response {
  return new Response(JSON.stringify(cuerpo), {
    status: estado,
    headers: { 'Content-Type': 'application/json' },
  })
}

function envelopeUsuarios(usuarios: unknown[] = [USUARIO]): Response {
  return envelope(
    {
      success: true,
      message: 'Usuarios consultados',
      data: usuarios,
      errors: null,
      timestamp: '2026-11-28T12:00:00Z',
    },
    200,
  )
}

function envelopeUsuario(estado: number, usuario: unknown = USUARIO): Response {
  return envelope(
    {
      success: true,
      message: 'Usuario creado. Se le envio la credencial por correo.',
      data: usuario,
      errors: null,
      timestamp: '2026-11-28T12:00:00Z',
    },
    estado,
  )
}

function envelopeError(mensaje: string, codigo: string, estado: number): Response {
  return envelope(
    {
      success: false,
      message: mensaje,
      data: null,
      errors: [{ codigo: codigo, detalle: mensaje }],
      timestamp: '2026-11-28T12:00:00Z',
    },
    estado,
  )
}

describe('store de usuarios', () => {
  let peticiones: Request[] = []

  beforeEach(() => {
    setActivePinia(createPinia())
    fijarToken('token-de-prueba')
    peticiones = []
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    fijarToken(null)
  })

  it('carga los usuarios de la organizacion con su rol y su estado', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (peticion: Request) => {
        peticiones.push(peticion)
        return envelopeUsuarios()
      }),
    )

    const usuarios = useUsuariosStore()
    await usuarios.cargar()

    expect(peticiones[0]?.url).toContain('/api/v1/usuarios')
    expect(usuarios.usuarios).toHaveLength(1)
    expect(usuarios.usuarios[0]?.rol).toBe('analista')
    expect(usuarios.usuarios[0]?.activo).toBe(true)
    expect(usuarios.cargados).toBe(true)
  })

  it('el alta se manda sin contrasena y devuelve el usuario creado', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (peticion: Request) => {
        peticiones.push(peticion)
        return envelopeUsuario(201)
      }),
    )

    const usuarios = useUsuariosStore()
    const resultado = await usuarios.crear(DATOS_ALTA)

    expect(resultado.ok).toBe(true)
    const cuerpo = await peticiones[0]?.text()
    expect(cuerpo).not.toContain('contrasena')
    expect(cuerpo).not.toContain('password')
    // El segundo apellido vacio viaja como nulo, no como cadena.
    expect(cuerpo).toContain('"apellido_2":null')
  })

  it('el fallo del correo devuelve el codigo y el mensaje: la cuenta si quedo creada', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        envelopeError(
          'La cuenta del usuario se creo, pero el correo con la credencial no pudo enviarse. Reenvia la credencial al usuario.',
          'notificacion_fallida',
          500,
        ),
      ),
    )

    const usuarios = useUsuariosStore()
    const resultado = await usuarios.crear(DATOS_ALTA)

    expect(resultado.ok).toBe(false)
    expect(resultado.ok === false && resultado.codigo).toBe('notificacion_fallida')
    expect(resultado.ok === false && resultado.mensaje).toContain(
      'no pudo enviarse',
    )
  })

  it('el cambio de rol se manda a la API y devuelve el usuario con el rol nuevo', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (peticion: Request) => {
        peticiones.push(peticion)
        return envelopeUsuario(200, { ...USUARIO, rol: 'auditor' })
      }),
    )

    const usuarios = useUsuariosStore()
    const resultado = await usuarios.cambiarRol(USUARIO.id, 'auditor')

    expect(resultado.ok).toBe(true)
    expect(peticiones[0]?.method).toBe('PATCH')
    expect(peticiones[0]?.url).toContain(USUARIO.id)
    expect(await peticiones[0]?.text()).toContain('"rol":"auditor"')
    expect(resultado.ok === true && resultado.usuario?.rol).toBe('auditor')
  })

  it('desactivar y reactivar cambian el estado de la cuenta', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (peticion: Request) => {
        peticiones.push(peticion)
        return envelopeUsuario(200, USUARIO)
      }),
    )

    const usuarios = useUsuariosStore()
    await usuarios.cambiarEstado(USUARIO.id, false)
    await usuarios.cambiarEstado(USUARIO.id, true)

    expect(await peticiones[0]?.text()).toContain('"activo":false')
    expect(await peticiones[1]?.text()).toContain('"activo":true')
  })

  it('el reenvio de la credencial se pide para el usuario', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (peticion: Request) => {
        peticiones.push(peticion)
        return envelopeUsuario(200, USUARIO)
      }),
    )

    const usuarios = useUsuariosStore()
    const resultado = await usuarios.reenviarCredencial(USUARIO.id)

    expect(resultado.ok).toBe(true)
    expect(peticiones[0]?.method).toBe('POST')
    expect(peticiones[0]?.url).toContain(`${USUARIO.id}/credencial`)
  })

  it('si la API lo deniega, guarda el mensaje y deja el listado vacio', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        envelopeError(
          'El permiso usuarios.gestionar es obligatorio',
          'prohibido',
          403,
        ),
      ),
    )

    const usuarios = useUsuariosStore()
    await usuarios.cargar()

    expect(usuarios.error).toBe('El permiso usuarios.gestionar es obligatorio')
    expect(usuarios.usuarios).toEqual([])
  })
})
