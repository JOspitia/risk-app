import { createMemoryHistory } from 'vue-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const mocks = vi.hoisted(() => ({
  manejador: null as (() => void | Promise<void>) | null,
}))

vi.mock('@/api/cliente', () => ({
  registrarManejadorNoAutenticado: (manejador: () => void | Promise<void>) => {
    mocks.manejador = manejador
  },
}))

const tienda = vi.hoisted(() => ({
  restaurada: true,
  autenticado: false,
  debeCambiarContrasena: false,
  restaurar: vi.fn(async () => {}),
  limpiar: vi.fn(),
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

import { crearRouter } from '@/router'

describe('guard de navegacion', () => {
  beforeEach(() => {
    tienda.restaurada = true
    tienda.autenticado = false
    tienda.debeCambiarContrasena = false
    tienda.restaurar.mockClear()
    tienda.limpiar.mockClear()
    permisos.permisos = []
    permisos.cargar.mockClear()
    permisos.tiene.mockReset()
    permisos.tiene.mockReturnValue(false)
  })

  it('deja pasar una ruta publica sin sesion', async () => {
    const router = crearRouter(createMemoryHistory())

    await router.push('/login')

    expect(router.currentRoute.value.name).toBe('login')
  })

  it('manda a iniciar sesion cuando no hay sesion', async () => {
    const router = crearRouter(createMemoryHistory())

    await router.push('/documentos')

    expect(router.currentRoute.value.name).toBe('login')
  })

  it('deja pasar una ruta protegida con sesion', async () => {
    tienda.autenticado = true
    const router = crearRouter(createMemoryHistory())

    await router.push('/documentos')

    expect(router.currentRoute.value.name).toBe('documentos')
  })

  it('registra la ruta separada de reportes con permiso de lectura', async () => {
    tienda.autenticado = true
    permisos.tiene.mockImplementation((permiso: string) => permiso === 'documentos.ver')
    const router = crearRouter(createMemoryHistory())

    await router.push('/reportes')

    expect(router.currentRoute.value.name).toBe('reportes-riesgo')
    expect(permisos.tiene).toHaveBeenCalledWith('documentos.ver')
  })

  it('manda al cambio de credencial cuando el backend lo pide', async () => {
    tienda.autenticado = true
    tienda.debeCambiarContrasena = true
    const router = crearRouter(createMemoryHistory())

    await router.push('/documentos')

    expect(router.currentRoute.value.name).toBe('cambiar-contrasena')
  })

  it('el cambio de credencial no se redirige a si mismo', async () => {
    tienda.autenticado = true
    tienda.debeCambiarContrasena = true
    const router = crearRouter(createMemoryHistory())

    await router.push('/cambiar-contrasena')

    expect(router.currentRoute.value.name).toBe('cambiar-contrasena')
  })

  it('restaura la sesion antes de decidir', async () => {
    tienda.restaurada = false
    tienda.autenticado = true
    const router = crearRouter(createMemoryHistory())

    await router.push('/documentos')

    expect(tienda.restaurar).toHaveBeenCalled()
    expect(router.currentRoute.value.name).toBe('documentos')
  })

  it('el cambio de credencial exige sesion', async () => {
    const router = crearRouter(createMemoryHistory())

    await router.push('/cambiar-contrasena')

    expect(router.currentRoute.value.name).toBe('login')
  })

  it('un 401 limpia la sesion y vuelve a la pantalla de acceso', async () => {
    tienda.autenticado = true
    const router = crearRouter(createMemoryHistory())
    await router.push('/documentos')

    await mocks.manejador?.()

    expect(tienda.limpiar).toHaveBeenCalled()
    expect(router.currentRoute.value.name).toBe('login')
  })

  it('la pantalla de la organizacion se abre con el permiso de gestionarla', async () => {
    tienda.autenticado = true
    permisos.tiene.mockImplementation(
      (permiso: string) => permiso === 'organizacion.gestionar',
    )
    const router = crearRouter(createMemoryHistory())

    await router.push('/organizacion')

    expect(permisos.cargar).toHaveBeenCalled()
    expect(router.currentRoute.value.name).toBe('organizacion')
  })

  it('sin el permiso, la pantalla de la organizacion devuelve al inicio', async () => {
    tienda.autenticado = true
    permisos.tiene.mockImplementation(
      (permiso: string) => permiso === 'documentos.ver',
    )
    const router = crearRouter(createMemoryHistory())

    await router.push('/organizacion')

    expect(router.currentRoute.value.name).toBe('inicio')
  })

  it('la pantalla de la organizacion no salta el cambio de credencial', async () => {
    tienda.autenticado = true
    tienda.debeCambiarContrasena = true
    permisos.tiene.mockImplementation(
      (permiso: string) => permiso === 'organizacion.gestionar',
    )
    const router = crearRouter(createMemoryHistory())

    await router.push('/organizacion')

    expect(router.currentRoute.value.name).toBe('cambiar-contrasena')
  })

  it('la pantalla de usuarios se abre con el permiso de gestionarlos', async () => {
    tienda.autenticado = true
    permisos.tiene.mockImplementation(
      (permiso: string) => permiso === 'usuarios.gestionar',
    )
    const router = crearRouter(createMemoryHistory())

    await router.push('/usuarios')

    expect(permisos.cargar).toHaveBeenCalled()
    expect(router.currentRoute.value.name).toBe('usuarios')
  })

  it('sin el permiso, la pantalla de usuarios devuelve al inicio', async () => {
    tienda.autenticado = true
    permisos.tiene.mockImplementation(
      (permiso: string) => permiso === 'documentos.ver',
    )
    const router = crearRouter(createMemoryHistory())

    await router.push('/usuarios')

    expect(router.currentRoute.value.name).toBe('inicio')
  })
})
