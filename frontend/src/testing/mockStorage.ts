/**
 * The simulated browser storage.
 *
 * jsdom does not provide `navigator.storage`: there is no `persist()`,
 * `persisted()`, or `estimate()`. Tests that need these methods (persistence
 * and available space) install this simulation to reach the required state.
 *
 * **This is a test double, not a second implementation**: application code
 * does not import it. It lives in `testing/` to make clear that it is not
 * production code.
 */

/** Options for configuring the simulation. */
export type OpcionesAlmacenamiento = {
  /** Whether the browser grants persistent storage. */
  persistenciasConcedidas?: boolean
  /** The quota reported by the browser, in megabytes. */
  cuotaMb?: number
  /** The usage reported by the browser, in megabytes. */
  usoMb?: number
  /** Whether the browser exposes `estimate()`. */
  conEspacio?: boolean
}

/** Simulation state exposed to the test. */
export type AlmacenamientoSimulado = {
  /** Number of persistence requests. */
  llamadasPersist: number
  /** Whether the browser grants the request. */
  persistenciasConcedidas: boolean
  /** Restores the browser to its previous state. */
  restaurar: () => void
}

const BYTES_POR_MB = 1024 * 1024

/**
 * Installs the storage simulation.
 *
 * Returns the state so the test can inspect how many times persistence was
 * requested (CA-04).
 */
export function simularAlmacenamiento(
  opciones: OpcionesAlmacenamiento = {},
): AlmacenamientoSimulado {
  const status: AlmacenamientoSimulado = {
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
        status.llamadasPersist += 1
        return status.persistenciasConcedidas
      },
      persisted: async (): Promise<boolean> => status.persistenciasConcedidas,
      estimate: async (): Promise<{ quota: number; usage: number }> => {
        if (!conEspacio) {
          throw new Error('The browser does not report available storage')
        }
        return { quota: cuotaMb * BYTES_POR_MB, usage: usoMb * BYTES_POR_MB }
      },
    },
  })

  status.restaurar = () => {
    if (original === undefined) {
      delete (navigator as unknown as Record<string, unknown>)['storage']
      return
    }
    Object.defineProperty(navigator, 'storage', original)
  }

  return status
}
