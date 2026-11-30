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
    nombre: 'Administrator',
    descripcion: 'Administra la organizacion',
    is_system: true,
    permisos: ['documentos.ver', 'organizacion.gestionar'],
  },
  {
    clave: 'analista',
    nombre: 'Risk Analyst',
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

    expect(wrapper.text()).toContain('Administrator')
    expect(wrapper.text()).toContain('Risk Analyst')
    expect(wrapper.text()).toContain('View documents and results')
    expect(wrapper.text()).toContain('Manage organization')
    expect(wrapper.text()).not.toContain('documentos.ver')
  })

  it('marca el rol de esta sesion y lista sus permisos', () => {
    const wrapper = montar()

    expect(wrapper.text()).toContain('Effective role:')
    expect(wrapper.text()).toContain('Permissions of this session')
  })

  it('el catalogo vacio se muestra como estado vacio, no como un error', () => {
    catalogo.roles = []
    catalogo.permisosEfectivos = []

    const wrapper = montar()

    expect(wrapper.text()).toContain('The role catalog is empty')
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
