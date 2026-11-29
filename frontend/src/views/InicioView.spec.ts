import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const tienda = vi.hoisted(() => ({
  cargando: false,
  autenticado: true,
  perfil: {
    id: '8f3c0000-0000-0000-0000-000000000000',
    nombres: 'Ana',
    apellido_1: 'Restrepo',
    apellido_2: null,
    display_name: 'Ana Restrepo Duque',
    rol: 'analista',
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
  tiene: vi.fn((_permiso: string): boolean => false),
}))

vi.mock('@/stores/permisos', () => ({
  usePermisosStore: () => permisos,
}))

/**
 * La capacidad del equipo.
 *
 * WebGPU no existe en el navegador de pruebas: lo que se comprueba aqui es
 * **que la comprobacion ocurre y que su resultado decide lo que se muestra**.
 */
const capacidad = vi.hoisted(() => ({
  capacidad: null as {
    webgpu: boolean
    vram_estimada_mb: number | null
    motivo: string | null
  } | null,
  espacio: null as { cuotaMb: number; libreMb: number } | null,
  detectando: false,
  compatible: true,
  motivo: null as string | null,
  vramEstimadaMb: 4000 as number | null,
  detectar: vi.fn(async () => {}),
}))

vi.mock('@/stores/capacidad', () => ({
  useCapacidadStore: () => capacidad,
}))

import InicioView from '@/views/InicioView.vue'

async function montarInicio() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', name: 'inicio', component: InicioView },
      { path: '/login', name: 'login', component: { template: '<p>acceso</p>' } },
      {
        path: '/organizacion',
        name: 'organizacion',
        component: { template: '<p>organizacion</p>' },
      },
    ],
  })
  await router.push('/')
  await router.isReady()
  const wrapper = mount(InicioView, { global: { plugins: [router] } })
  return { wrapper, router }
}

describe('InicioView', () => {
  beforeEach(() => {
    tienda.cerrarSesion.mockReset()
    tienda.cerrarSesion.mockResolvedValue(undefined)
    permisos.permisos = []
    permisos.cargados = true
    permisos.cargando = false
    permisos.error = null
    permisos.cargar.mockClear()
    permisos.tiene.mockReset()
    permisos.tiene.mockReturnValue(false)
    capacidad.capacidad = { webgpu: true, vram_estimada_mb: 4000, motivo: null }
    capacidad.espacio = { cuotaMb: 102400, libreMb: 101376 }
    capacidad.detectando = false
    capacidad.compatible = true
    capacidad.motivo = null
    capacidad.vramEstimadaMb = 4000
    capacidad.detectar.mockClear()
  })

  it('se monta y muestra el titulo', () => {
    const wrapper = mount(InicioView, {
      global: {
        plugins: [
          createRouter({
            history: createMemoryHistory(),
            routes: [{ path: '/', name: 'inicio', component: InicioView }],
          }),
        ],
      },
    })

    expect(wrapper.text()).toContain('Risk-app')
  })

  it('muestra el perfil del usuario', async () => {
    const { wrapper } = await montarInicio()

    expect(wrapper.text()).toContain('Ana Restrepo Duque')
    expect(wrapper.text()).toContain('analista')
  })

  it('cierra la sesion y vuelve a la pantalla de acceso', async () => {
    const { wrapper, router } = await montarInicio()

    await wrapper.find('#salir').trigger('click')
    await flushPromises()

    expect(tienda.cerrarSesion).toHaveBeenCalled()
    expect(router.currentRoute.value.name).toBe('login')
  })

  it('muestra los permisos efectivos de la sesion', async () => {
    permisos.permisos = ['documentos.ver', 'documentos.analizar']

    const { wrapper } = await montarInicio()
    await flushPromises()

    expect(permisos.cargar).toHaveBeenCalled()
    expect(wrapper.text()).toContain('documentos.ver')
    expect(wrapper.text()).toContain('documentos.analizar')
  })

  it('el acceso a la matriz de roles aparece solo con el permiso de gestionarla', async () => {
    const sinPermiso = await montarInicio()
    await flushPromises()
    expect(sinPermiso.wrapper.find('a[href="/organizacion"]').exists()).toBe(
      false,
    )

    permisos.tiene.mockImplementation(
      (permiso: string) => permiso === 'organizacion.gestionar',
    )
    const conPermiso = await montarInicio()
    await flushPromises()
    expect(conPermiso.wrapper.find('a[href="/organizacion"]').exists()).toBe(
      true,
    )
  })

  it('la capacidad del equipo se comprueba al entrar y su resultado decide lo que se muestra', async () => {
    // CA-01: la comprobacion ocurre al entrar, antes de que la persona elija
    // un archivo, y el resultado decide que se muestra.
    const { wrapper } = await montarInicio()
    await flushPromises()

    expect(capacidad.detectar).toHaveBeenCalled()
    expect(wrapper.text()).toContain('Este equipo')
    expect(wrapper.text()).toContain('WebGPU')
    expect(wrapper.text()).toContain('Disponible')
  })

  it('sin WebGPU el mensaje dice que falta, por que y que hacer', async () => {
    // CA-02: no es un error generico ni una pantalla vacia.
    capacidad.compatible = false
    capacidad.motivo =
      'Este navegador no tiene WebGPU, que es lo que el motor necesita para correr en el equipo. Chrome o Edge en un equipo con GPU compatible lo tienen.'

    const { wrapper } = await montarInicio()
    await flushPromises()

    const texto = wrapper.text()
    expect(texto).toContain('WebGPU')
    expect(texto).toContain('Chrome o Edge')
    expect(texto).toContain('bloqueado')
  })

  it('el aviso de WebGPU lleva a la documentacion del navegador', async () => {
    // SP-08: el aviso tiene que decir donde mirar.
    capacidad.compatible = false
    capacidad.motivo = 'Este navegador no tiene WebGPU.'

    const { wrapper } = await montarInicio()
    await flushPromises()

    const enlace = wrapper.find(
      'a[href="https://developer.chrome.com/docs/web-platform/webgpu"]',
    )
    expect(enlace.exists()).toBe(true)
  })
})
