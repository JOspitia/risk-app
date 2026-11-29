/**
 * El almacenamiento del navegador, simulado.
 *
 * jsdom no tiene `navigator.storage`: no hay `persist()`, ni `persisted()`, ni
 * `estimate()`. Las pruebas que necesitan de ellos (la persistencia, el
 * espacio libre) instalan esta simulacion y llegan al estado que necesitan.
 *
 * **Esto es un doble de prueba, no una segunda implementacion**: el codigo de
 * la aplicacion no lo importa. Vive en `testing/` para que quede claro que
 * no es codigo de produccion.
 */

/** Como se puede pedir la simulacion. */
export type OpcionesAlmacenamiento = {
  /** Lo que el navegador concede al pedir almacenamiento persistente. */
  persistenciasConcedidas?: boolean
  /** La cuota que el navegador dice que hay, en megabytes. */
  cuotaMb?: number
  /** El uso que el navegador dice que hay, en megabytes. */
  usoMb?: number
  /** Si el navegador expone `estimate()`. */
  conEspacio?: boolean
}

/** La simulacion, con lo que se puede mirar desde la prueba. */
export type AlmacenamientoSimulado = {
  /** Cuantas veces se pidio la persistencia. */
  llamadasPersist: number
  /** Lo que el navegador concede. */
  persistenciasConcedidas: boolean
  /** Deja el navegador como estaba. */
  restaurar: () => void
}

const BYTES_POR_MB = 1024 * 1024

/**
 * Instala la simulacion del almacenamiento.
 *
 * Devuelve el estado, para que la prueba pueda mirar cuantas veces se pidio
 * la persistencia (CA-04).
 */
export function simularAlmacenamiento(
  opciones: OpcionesAlmacenamiento = {},
): AlmacenamientoSimulado {
  const estado: AlmacenamientoSimulado = {
    llamadasPersist: 0,
    persistenciasConcedidas: opciones.persistenciasConcedidas ?? true,
    restaurar: () => undefined,
  }

  const cuotaMb = opciones.cuotaMb ?? 102400
  const usoMb = opciones.usoMb ?? 1024
  const conEspacio = opciones.conEspacio ?? true

  const original = Object.getOwnPropertyDescriptor(navigator, 'storage')

  Object.defineProperty(navigator, 'storage', {
    configurable: true,
    value: {
      persist: async (): Promise<boolean> => {
        estado.llamadasPersist += 1
        return estado.persistenciasConcedidas
      },
      persisted: async (): Promise<boolean> => estado.persistenciasConcedidas,
      estimate: async (): Promise<{ quota: number; usage: number }> => {
        if (!conEspacio) {
          throw new Error('El navegador no informa del espacio')
        }
        return { quota: cuotaMb * BYTES_POR_MB, usage: usoMb * BYTES_POR_MB }
      },
    },
  })

  estado.restaurar = () => {
    if (original === undefined) {
      delete (navigator as unknown as Record<string, unknown>)['storage']
      return
    }
    Object.defineProperty(navigator, 'storage', original)
  }

  return estado
}
