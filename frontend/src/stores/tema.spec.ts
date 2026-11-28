import { createPinia, setActivePinia } from 'pinia'
import { beforeEach, describe, expect, it } from 'vitest'

import {
  CLAVE_TEMA,
  TEMA_POR_DEFECTO,
  leerTemaGuardado,
  useTemaStore,
} from '@/stores/tema'

describe('store del tema', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    window.localStorage.clear()
    document.documentElement.removeAttribute('data-tema')
  })

  it('arranca en el modo por defecto, que es el oscuro', () => {
    const tema = useTemaStore()

    expect(tema.tema).toBe(TEMA_POR_DEFECTO)
    expect(tema.oscuro).toBe(true)
  })

  it('el modo por defecto no sigue al sistema operativo', () => {
    // El modo es decision del proyecto, no preferencia del equipo.
    expect(TEMA_POR_DEFECTO).toBe('oscuro')
  })

  it('aplica el modo en el atributo data-tema del documento', () => {
    const tema = useTemaStore()

    tema.establecer('claro')

    expect(document.documentElement.dataset['tema']).toBe('claro')
  })

  it('alterna entre los dos modos y guarda la preferencia', () => {
    const tema = useTemaStore()

    tema.alternar()

    expect(tema.tema).toBe('claro')
    expect(tema.oscuro).toBe(false)
    expect(window.localStorage.getItem(CLAVE_TEMA)).toBe('claro')

    tema.alternar()

    expect(tema.tema).toBe('oscuro')
    expect(window.localStorage.getItem(CLAVE_TEMA)).toBe('oscuro')
  })

  it('restaura la preferencia guardada antes de pintar', () => {
    window.localStorage.setItem(CLAVE_TEMA, 'claro')
    const tema = useTemaStore()

    tema.aplicarAntesDePintar()

    expect(tema.tema).toBe('claro')
    expect(document.documentElement.dataset['tema']).toBe('claro')
  })

  it('ignora una preferencia guardada que no es un modo valido', () => {
    // Una clave de `localStorage` la puede haber escrito cualquiera.
    window.localStorage.setItem(CLAVE_TEMA, 'morado')
    const tema = useTemaStore()

    tema.aplicarAntesDePintar()

    expect(tema.tema).toBe(TEMA_POR_DEFECTO)
  })

  it('leerTemaGuardado devuelve null cuando no hay nada guardado', () => {
    expect(leerTemaGuardado()).toBeNull()
  })
})
