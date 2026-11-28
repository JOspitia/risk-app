import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { Rol } from '@/stores/catalogo'

const catalogo = vi.hoisted(() => ({
  roles: [] as Rol[],
  permisosEfectivos: [] as string[],
  cargados: true,
  cargando: false,
  error: null as string | null,
  cargar: vi.fn(async () => {}),
}))

vi.mock('@/stores/catalogo', () => ({
  useCatalogoStore: () => catalogo,
}))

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

import OrganizacionView from '@/views/OrganizacionView.vue'

const ROLES: Rol[] = [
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

function montar() {
  return mount(OrganizacionView)
}

describe('OrganizacionView', () => {
  beforeEach(() => {
    catalogo.roles = ROLES
    catalogo.permisosEfectivos = [
      'documentos.ver',
      'organizacion.gestionar',
    ]
    catalogo.cargados = true
    catalogo.cargando = false
    catalogo.error = null
    catalogo.cargar.mockClear()
  })

  it('muestra los roles del catalogo con los permisos de cada uno', () => {
    const wrapper = montar()

    expect(wrapper.text()).toContain('Administrador')
    expect(wrapper.text()).toContain('Analista de Riesgos')
    expect(wrapper.text()).toContain('documentos.ver')
    expect(wrapper.text()).toContain('organizacion.gestionar')
  })

  it('marca el rol de esta sesion y lista sus permisos', () => {
    const wrapper = montar()

    expect(wrapper.text()).toContain('rol actual')
    expect(wrapper.text()).toContain('Permisos de esta sesion')
  })

  it('el catalogo vacio se muestra como estado vacio, no como un error', () => {
    catalogo.roles = []
    catalogo.permisosEfectivos = []

    const wrapper = montar()

    expect(wrapper.text()).toContain('El catalogo de roles esta vacio')
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  })

  it('el error de la API se queda en la pantalla con su mensaje', () => {
    catalogo.error = 'El permiso organizacion.gestionar es obligatorio'

    const wrapper = montar()

    expect(wrapper.text()).toContain(
      'El permiso organizacion.gestionar es obligatorio',
    )
    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
  })
})
