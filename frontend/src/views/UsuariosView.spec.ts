import { flushPromises, mount } from '@vue/test-utils'
import type { VueWrapper } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * La pantalla de administracion de usuarios (HU-03).
 *
 * Aqui se comprueba lo que **se ve**: el listado con su rol y su estado, el
 * alta, el cambio de rol, la desactivacion y el reenvio de la credencial. El
 * contrato con la API esta en la prueba del store.
 *
 * El store de la sesion va de mentira: lo que interesa es la organizacion
 * del administrador y su id. Los demas stores son los de verdad, con la
 * API interceptada.
 */
const sesion = vi.hoisted(() => ({
  perfil: {
    id: '8f3c0000-0000-0000-0000-000000000000',
    nombres: 'Ana',
    apellido_1: 'Restrepo',
    apellido_2: null,
    display_name: 'Ana Restrepo Duque',
    rol: 'admin',
    organizacion_id: 'c41a0000-0000-0000-0000-000000000000',
    debe_cambiar_contrasena: false,
  },
}))

vi.mock('@/stores/sesion', () => ({
  useSesionStore: () => sesion,
}))

import { fijarToken } from '@/api/cliente'
import UsuariosView from '@/views/UsuariosView.vue'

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

/** La cuenta de quien esta en la pantalla: es la que no se puede degradar. */
const ID_DE_LA_SESION = '8f3c0000-0000-0000-0000-000000000000'

const USUARIO_DE_LA_SESION = {
  ...USUARIO,
  id: ID_DE_LA_SESION,
  nombres: 'Ana',
  apellido_1: 'Restrepo',
  apellido_2: null,
  display_name: 'Ana Restrepo Duque',
  correo: 'ana@ejemplo.com',
  rol: 'admin',
  debe_cambiar_contrasena: false,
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

function envelopeCatalogo(): Response {
  return envelope(
    {
      success: true,
      message: 'Catalogo consultado',
      data: {
        permisos_efectivos: ['usuarios.gestionar'],
        roles: [
          {
            clave: 'admin',
            nombre: 'Administrador',
            descripcion: 'Administra la organizacion',
            is_system: true,
            permisos: ['usuarios.gestionar'],
          },
          {
            clave: 'analista',
            nombre: 'Analista',
            descripcion: 'Analiza documentos',
            is_system: true,
            permisos: ['documentos.ver'],
          },
        ],
      },
      errors: null,
      timestamp: '2026-11-28T12:00:00Z',
    },
    200,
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

describe('UsuariosView', () => {
  let peticiones: Request[] = []
  /** Los cuerpos de las peticiones, para no leerlos dos veces. */
  let cuerpos: Record<string, unknown>[] = []
  /** Como responde el listado. Cambia para el estado vacio. */
  let listado: () => Response
  /** Como responde el alta. */
  let alta: () => Response
  /** Como responde el cambio de un usuario. */
  let modificacion: (cuerpo: Record<string, unknown>) => Response

  beforeEach(() => {
    setActivePinia(createPinia())
    fijarToken('token-de-prueba')
    peticiones = []
    cuerpos = []
    listado = () => envelopeUsuarios()
    alta = () =>
      envelope(
        {
          success: true,
          message: 'Usuario creado. Se le envio la credencial por correo.',
          data: USUARIO,
          errors: null,
          timestamp: '2026-11-28T12:00:00Z',
        },
        201,
      )
    modificacion = (cuerpo) =>
      envelope(
        {
          success: true,
          message: 'Usuario modificado',
          data: {
            ...USUARIO,
            rol: (cuerpo['rol'] as string | undefined) ?? USUARIO.rol,
            activo: (cuerpo['activo'] as boolean | undefined) ?? USUARIO.activo,
          },
          errors: null,
          timestamp: '2026-11-28T12:00:00Z',
        },
        200,
      )

    vi.stubGlobal(
      'fetch',
      vi.fn(async (peticion: Request) => {
        peticiones.push(peticion)
        const url = peticion.url
        if (peticion.method === 'GET' && url.includes('/api/v1/roles')) {
          return envelopeCatalogo()
        }
        if (peticion.method === 'GET' && url.includes('/api/v1/usuarios')) {
          return listado()
        }
        if (peticion.method === 'POST' && url.includes('/credencial')) {
          return envelope(
            {
              success: true,
              message: 'Credencial reenviada',
              data: { ...USUARIO, debe_cambiar_contrasena: true },
              errors: null,
              timestamp: '2026-11-28T12:00:00Z',
            },
            200,
          )
        }
        if (peticion.method === 'PATCH') {
          const cuerpo = JSON.parse(await peticion.text()) as Record<string, unknown>
          cuerpos.push(cuerpo)
          return modificacion(cuerpo)
        }
        if (peticion.method === 'POST') {
          const cuerpo = JSON.parse(await peticion.text()) as Record<string, unknown>
          cuerpos.push(cuerpo)
          return alta()
        }
        return envelopeError('Ruta sin stub', 'desconocido', 500)
      }),
    )
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    fijarToken(null)
  })

  async function montar() {
    const wrapper = mount(UsuariosView)
    await flushPromises()
    return wrapper
  }

  /** Rellena el formulario de alta y lo envia. */
  async function enviarAlta(wrapper: VueWrapper) {
    await wrapper.find('#nuevo-usuario').trigger('click')
    await wrapper.find('#nombres').setValue('Luis')
    await wrapper.find('#apellido_1').setValue('Ramirez')
    await wrapper.find('#correo').setValue('luis@ejemplo.com')
    await wrapper.find('#rol').setValue('analista')
    await wrapper.find('form').trigger('submit')
    await flushPromises()
  }

  it('lista los usuarios con su rol y su estado', async () => {
    const wrapper = await montar()

    expect(wrapper.text()).toContain('Luis Ramirez Osorio')
    expect(wrapper.text()).toContain('luis@ejemplo.com')
    expect(wrapper.text()).toContain('Activo')
    expect(wrapper.text()).toContain('Cambio pendiente')
    const selector = wrapper.find(`#rol-${USUARIO.id}`)
      .element as HTMLSelectElement
    expect(selector.value).toBe('analista')
  })

  it('la organizacion sin usuarios se muestra como estado vacio', async () => {
    listado = () => envelopeUsuarios([])

    const wrapper = await montar()

    expect(wrapper.text()).toContain('Todavia no hay usuarios en la organizacion')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  })

  it('el alta no pide contrasena y se envia con la organizacion del administrador', async () => {
    const wrapper = await montar()

    await enviarAlta(wrapper)

    expect(wrapper.find('input[type="password"]').exists()).toBe(false)
    const peticion = peticiones.find(
      (p) => p.method === 'POST' && p.url.endsWith('/api/v1/usuarios'),
    )
    expect(peticion).toBeDefined()
    expect(cuerpos[0]).toEqual({
      nombres: 'Luis',
      apellido_1: 'Ramirez',
      apellido_2: null,
      correo: 'luis@ejemplo.com',
      rol: 'analista',
      organizacion_id: ORGANIZACION,
    })
  })

  it('un correo duplicado se muestra en el campo del correo', async () => {
    alta = () =>
      envelopeError('Ya existe un usuario con ese correo', 'correo_duplicado', 409)

    const wrapper = await montar()
    await enviarAlta(wrapper)

    expect(wrapper.find('#correo-error').text()).toContain(
      'Ya existe un usuario con ese correo',
    )
  })

  it('el fallo del correo dice que la cuenta si existe y recarga el listado', async () => {
    alta = () =>
      envelopeError(
        'La cuenta del usuario se creo, pero el correo con la credencial no pudo enviarse. Reenvia la credencial al usuario.',
        'notificacion_fallida',
        500,
      )

    const wrapper = await montar()
    await enviarAlta(wrapper)

    expect(wrapper.text()).toContain('no pudo enviarse')
    const listados = peticiones.filter(
      (p) => p.method === 'GET' && p.url.includes('/api/v1/usuarios'),
    )
    expect(listados).toHaveLength(2)
  })

  it('el cambio de rol se guarda y la fila muestra el rol nuevo', async () => {
    const wrapper = await montar()

    await wrapper.find(`#rol-${USUARIO.id}`).setValue('admin')
    await flushPromises()

    expect(cuerpos[0]).toEqual({ rol: 'admin' })
    const selector = wrapper.find(`#rol-${USUARIO.id}`)
      .element as HTMLSelectElement
    expect(selector.value).toBe('admin')
  })

  it('desactivar y reactivar cambian el estado de la cuenta', async () => {
    const wrapper = await montar()

    await wrapper.find(`#desactivar-${USUARIO.id}`).trigger('click')
    await flushPromises()
    await wrapper.find('#confirmar-desactivacion').trigger('click')
    await flushPromises()

    expect(cuerpos[0]).toEqual({ activo: false })
    expect(wrapper.text()).toContain('Inactivo')

    await wrapper.find(`#reactivar-${USUARIO.id}`).trigger('click')
    await flushPromises()

    expect(cuerpos[1]).toEqual({ activo: true })
    expect(wrapper.text()).toContain('Activo')
  })

  it('no se puede desactivar al ultimo administrador y el motivo se muestra', async () => {
    modificacion = () =>
      envelopeError(
        'La organizacion no puede quedar sin un administrador activo',
        'ultimo_administrador',
        422,
      )

    const wrapper = await montar()
    await wrapper.find(`#desactivar-${USUARIO.id}`).trigger('click')
    await flushPromises()
    await wrapper.find('#confirmar-desactivacion').trigger('click')
    await flushPromises()

    expect(wrapper.text()).toContain(
      'La organizacion no puede quedar sin un administrador activo',
    )
  })

  it('reenviar la credencial avisa que se mando al correo', async () => {
    const wrapper = await montar()

    await wrapper.find(`#reenviar-${USUARIO.id}`).trigger('click')
    await flushPromises()

    const peticion = peticiones.find((p) => p.url.includes('/credencial'))
    expect(peticion?.url).toContain(USUARIO.id)
    expect(wrapper.text()).toContain('Credencial reenviada')
  })

  it('un 403 se queda en la pantalla con su mensaje', async () => {
    listado = () =>
      envelopeError(
        'El permiso usuarios.gestionar es obligatorio',
        'prohibido',
        403,
      )

    const wrapper = await montar()

    expect(wrapper.text()).toContain('El permiso usuarios.gestionar es obligatorio')
    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
    // El error no deja el estado de carga colgado en la pantalla.
    expect(wrapper.text()).not.toContain('Cargando...')
  })

  it('un administrador no puede quitarse permisos a si mismo y la fila vuelve a su rol', async () => {
    listado = () => envelopeUsuarios([USUARIO_DE_LA_SESION])
    modificacion = () =>
      envelopeError(
        'Un administrador no puede cambiarse a si mismo un rol con menos permisos',
        'cambio_de_rol_propio',
        422,
      )

    const wrapper = await montar()
    await wrapper.find(`#rol-${ID_DE_LA_SESION}`).setValue('analista')
    await flushPromises()

    expect(wrapper.text()).toContain(
      'Un administrador no puede cambiarse a si mismo un rol con menos permisos',
    )
    const selector = wrapper.find(`#rol-${ID_DE_LA_SESION}`)
      .element as HTMLSelectElement
    expect(selector.value).toBe('admin')
  })
})
