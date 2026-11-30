import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const tienda = vi.hoisted(() => ({
  cargando: false,
  autenticado: true,
  perfil: {
    id: '8f3c0000-0000-0000-0000-000000000000',
    nombres: 'Carlos',
    apellido_1: 'Gomez',
    apellido_2: null,
    display_name: 'Carlos Gomez',
    rol: 'admin',
    organizacion_id: 'c41a0000-0000-0000-0000-000000000000',
    debe_cambiar_contrasena: false,
  },
  cerrarSesion: vi.fn(),
}))

vi.mock('@/stores/sesion', () => ({
  useSesionStore: () => tienda,
}))

const permisos = vi.hoisted(() => ({
  permisos: [] as string[],
  cargados: true,
  cargando: false,
  error: null as string | null,
  cargar: vi.fn(async () => {}),
  tiene: vi.fn((_p: string): boolean => false),
}))

vi.mock('@/stores/permisos', () => ({
  usePermisosStore: () => permisos,
}))

import AppShell from './AppShell.vue'

async function montarShell(rutaActual = '/') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'inicio', component: { template: '<p>inicio</p>' } },
      { path: '/login', name: 'login', component: { template: '<p>login</p>' } },
      { path: '/documentos', name: 'documentos', component: { template: '<p>documentos</p>' } },
      { path: '/trabajos', name: 'trabajos', component: { template: '<p>trabajos</p>' } },
      { path: '/resumen', name: 'resumen', component: { template: '<p>resumen</p>' } },
      { path: '/riesgos', name: 'riesgos', component: { template: '<p>riesgos</p>' } },
      { path: '/seguimientos', name: 'seguimientos', component: { template: '<p>seguimientos</p>' } },
      { path: '/aceptaciones', name: 'aceptaciones', component: { template: '<p>aceptaciones</p>' } },
      { path: '/motor', name: 'motor-config', component: { template: '<p>motor</p>' } },
      { path: '/plantillas', name: 'plantillas', component: { template: '<p>plantillas</p>' } },
      { path: '/organizacion', name: 'organizacion', component: { template: '<p>organizacion</p>' } },
      { path: '/usuarios', name: 'usuarios', component: { template: '<p>usuarios</p>' } },
    ],
  })
  await router.push(rutaActual)
  await router.isReady()
  const pinia = createPinia()
  const wrapper = mount(AppShell, {
    global: { plugins: [router, pinia] },
    slots: {
      default: '<div id="contenido-prueba">Contenido dentro del shell</div>',
    },
  })
  return { wrapper, router }
}

describe('AppShell', () => {
  beforeEach(() => {
    tienda.cerrarSesion.mockReset()
    tienda.cerrarSesion.mockResolvedValue(undefined)
    permisos.tiene.mockReset()
    permisos.tiene.mockReturnValue(false)
  })

  it('renderiza la barra superior con el nombre del usuario y su rol', async () => {
    const { wrapper } = await montarShell()
    expect(wrapper.text()).toContain('Risk-app')
    expect(wrapper.text()).toContain('Carlos Gomez')
    expect(wrapper.text()).toContain('(admin)')
    expect(wrapper.find('#contenido-prueba').exists()).toBe(true)
    const shell = wrapper.find('div.h-dvh')
    expect(shell.classes()).toContain('fixed')
    expect(shell.classes()).toContain('inset-x-0')
    expect(shell.classes()).toContain('top-0')
    expect(shell.classes()).toContain('w-full')
    expect(wrapper.find('main').classes()).toContain('min-h-0')
    expect(wrapper.find('main').classes()).toContain('min-w-0')
    expect(wrapper.find('main').classes()).toContain('overscroll-contain')
  })

  it('muestra los enlaces principales en la barra lateral', async () => {
    const { wrapper } = await montarShell()
    expect(wrapper.find('a[href="/"]').exists()).toBe(true)
    expect(wrapper.find('a[href="/documentos"]').exists()).toBe(true)
    expect(wrapper.find('a[href="/trabajos"]').exists()).toBe(false)
  })

  it('muestra seguimiento cuando el permiso de lectura está concedido', async () => {
    permisos.tiene.mockImplementation((permiso: string) => permiso === 'documentos.ver')
    const { wrapper } = await montarShell()
    expect(wrapper.find('a[href="/trabajos"]').text()).toContain('Analysis jobs')
  })

  it('agrupa el portafolio bajo un único enlace lateral Riesgos', async () => {
    permisos.tiene.mockImplementation((permiso: string) => permiso === 'documentos.ver')
    const { wrapper } = await montarShell('/seguimientos')
    const lateral = wrapper.get('aside nav')
    const enlaceRiesgos = lateral.find('a[href="/resumen"]')

    expect(enlaceRiesgos.text()).toContain('Vulnerabilities')
    expect(enlaceRiesgos.classes()).toContain('border-primario')
    expect(lateral.findAll('a').filter((enlace) =>
      ['/resumen', '/riesgos', '/seguimientos', '/aceptaciones'].includes(
        enlace.attributes('href') ?? '',
      ),
    )).toHaveLength(1)
  })

  it('oculta los enlaces de administracion si no se tiene el permiso correspondiente', async () => {
    permisos.tiene.mockReturnValue(false)
    const { wrapper } = await montarShell()
    expect(wrapper.find('a[href="/motor"]').exists()).toBe(false)
    expect(wrapper.find('a[href="/plantillas"]').exists()).toBe(false)
    expect(wrapper.find('a[href="/organizacion"]').exists()).toBe(false)
    expect(wrapper.find('a[href="/usuarios"]').exists()).toBe(false)
  })

  it('muestra los enlaces de administracion cuando los permisos estan concedidos', async () => {
    permisos.tiene.mockImplementation(
      (p: string) =>
        p === 'configuracion.ver' || p === 'plantillas.ver' || p === 'usuarios.gestionar',
    )
    const { wrapper } = await montarShell()
    expect(wrapper.find('a[href="/motor"]').exists()).toBe(true)
    expect(wrapper.find('a[href="/plantillas"]').text()).toContain('Templates')
    expect(wrapper.find('a[href="/usuarios"]').exists()).toBe(true)
    expect(wrapper.find('a[href="/organizacion"]').exists()).toBe(false)
  })

  it('el boton salir cierra la sesion y redirige a login', async () => {
    const { wrapper, router } = await montarShell()
    await wrapper.find('#shell-salir').trigger('click')
    await flushPromises()
    expect(tienda.cerrarSesion).toHaveBeenCalled()
    expect(router.currentRoute.value.name).toBe('login')
  })
})
