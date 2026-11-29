import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useDescargasStore } from '@/stores/descargas'
import { simularCoordinacionWebllm } from '@/testing/webllmNavegadorSimulado'

/**
 * El motor, simulado.
 *
 * La descarga real son cientos de megabytes: aqui se simula el motor y la
 * cache del navegador. Lo que se prueba es la **logica de la aplicacion**,
 * que es la que decide que se limpia, que se reintenta y que se avisa.
 */
const motor = vi.hoisted(() => ({
  enCache: new Set<string>(),
  crear: vi.fn(),
  borrar: vi.fn(),
  tiene: vi.fn(),
}))

vi.mock('@mlc-ai/web-llm', () => ({
  CreateWebWorkerMLCEngine: motor.crear,
  hasModelInCache: motor.tiene,
  deleteModelAllInfoInCache: motor.borrar,
}))

const MODELO = 'Llama-3.2-3B-Instruct-q4f16_1-MLC'
const BYTES = 2200 * 1024 * 1024
let restaurarCoordinacion: () => void

describe('useDescargasStore', () => {
  beforeEach(() => {
    restaurarCoordinacion = simularCoordinacionWebllm()
    setActivePinia(createPinia())
    motor.enCache.clear()
    motor.crear.mockReset()
    motor.borrar.mockReset()
    motor.borrar.mockResolvedValue(undefined)
    motor.tiene.mockReset()
    motor.tiene.mockImplementation(async (modeloId: string) => motor.enCache.has(modeloId))
  })

  afterEach(() => {
    restaurarCoordinacion()
  })

  it('la segunda visita no descarga: el modelo de la cache se reconoce', async () => {
    // CA-07: la cache se consulta antes de descargar, y la segunda visita no
    // baja nada.
    motor.enCache.add(MODELO)
    const store = useDescargasStore()

    await store.comprobar(MODELO)

    expect(store.estadoDe(MODELO).estado).toBe('descargado')
    expect(motor.crear).not.toHaveBeenCalled()
  })

  it('un fallo de descarga se limpia antes de reintentar', async () => {
    // CA-08: la cache parcial no sirve, y se limpia antes de reintentar.
    motor.crear
      .mockRejectedValueOnce(new Error('Failed to fetch'))
      .mockResolvedValueOnce({})
    const store = useDescargasStore()

    await store.descargar(MODELO, BYTES)

    expect(store.estadoDe(MODELO).estado).toBe('descargado')
    expect(motor.borrar).toHaveBeenCalledTimes(1)
    // El borrado ocurre **antes** del segundo intento.
    const borrado = motor.borrar.mock.invocationCallOrder[0] ?? 0
    const segundoIntento = motor.crear.mock.invocationCallOrder[1] ?? 0
    expect(borrado).toBeLessThan(segundoIntento)
  })

  it('una descarga que falla por red avisa y limpia la cache parcial', async () => {
    // SP-03: se cancela, se muestra el error y se ofrece reintentar.
    motor.crear.mockRejectedValue(new Error('Failed to fetch'))
    const store = useDescargasStore()

    await store.descargar(MODELO, BYTES)

    const estado = store.estadoDe(MODELO)
    expect(estado.estado).toBe('error')
    expect(estado.error?.codigo).toBe('red')
    expect(motor.borrar).toHaveBeenCalled()
  })

  it('la descarga que supera el tiempo maximo se cancela con un mensaje claro', async () => {
    // SP-04: el tiempo limite cancela la descarga y el mensaje lo dice.
    motor.crear.mockImplementation(() => new Promise(() => {}))
    const store = useDescargasStore()

    await store.descargar(MODELO, BYTES, 1000)

    const estado = store.estadoDe(MODELO)
    expect(estado.estado).toBe('error')
    expect(estado.error?.codigo).toBe('timeout')
    expect(estado.error?.mensaje).toContain('minuto')
  })

  it('sin espacio en disco, el error dice cuanto se necesita', async () => {
    // SP-06: el mensaje dice cuanto pide el modelo y cuanto hay.
    motor.crear.mockRejectedValue(new Error('QuotaExceededError: not enough space'))
    const store = useDescargasStore()

    await store.descargar(MODELO, BYTES, undefined, 512)

    const estado = store.estadoDe(MODELO)
    expect(estado.error?.codigo).toBe('sin_espacio')
    expect(estado.error?.mensaje).toContain('2.2 GB')
    expect(estado.error?.mensaje).toContain('512 MB')
  })

  it('una cache danada se limpia y se vuelve a descargar', async () => {
    // SP-07: el modelo estaba en la cache y no se puede inicializar.
    motor.tiene.mockResolvedValue(true)
    motor.crear
      .mockRejectedValueOnce(new Error('No se pudo leer el archivo de parametros'))
      .mockResolvedValueOnce({})
    const store = useDescargasStore()

    await store.descargar(MODELO, BYTES)

    expect(store.estadoDe(MODELO).estado).toBe('descargado')
    expect(motor.crear).toHaveBeenCalledTimes(2)
    expect(motor.borrar).toHaveBeenCalled()
  })
})
