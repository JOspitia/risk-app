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
export type StorageSimulationOptions = {
  /** Whether the browser grants persistent storage. */
  persistenceGranted?: boolean
  /** The quota reported by the browser, in megabytes. */
  quotaMb?: number
  /** The usage reported by the browser, in megabytes. */
  usageMb?: number
  /** Whether the browser exposes `estimate()`. */
  withSpace?: boolean
}

/** Simulation state exposed to the test. */
export type SimulatedStorage = {
  /** Number of persistence requests. */
  persistCalls: number
  /** Whether the browser grants the request. */
  persistenceGranted: boolean
  /** Restores the browser to its previous state. */
  restore: () => void
}

const BYTES_PER_MB = 1024 * 1024

/**
 * Installs the storage simulation.
 *
 * Returns the state so the test can inspect how many times persistence was
 * requested (CA-04).
 */
export function simulateStorage(
  options: StorageSimulationOptions = {},
): SimulatedStorage {
  const status: SimulatedStorage = {
    persistCalls: 0,
    persistenceGranted: options.persistenceGranted ?? true,
    restore: () => undefined,
  }

  const quotaMb = options.quotaMb ?? 102400
  const usageMb = options.usageMb ?? 1024
  const withSpace = options.withSpace ?? true

  const original = Object.getOwnPropertyDescriptor(navigator, 'storage')

  Object.defineProperty(navigator, 'storage', {
    configurable: true,
    value: {
      persist: async (): Promise<boolean> => {
        status.persistCalls += 1
        return status.persistenceGranted
      },
      persisted: async (): Promise<boolean> => status.persistenceGranted,
      estimate: async (): Promise<{ quota: number; usage: number }> => {
        if (!withSpace) {
          throw new Error('The browser does not report available storage')
        }
        return { quota: quotaMb * BYTES_PER_MB, usage: usageMb * BYTES_PER_MB }
      },
    },
  })

  status.restore = () => {
    if (original === undefined) {
      delete (navigator as unknown as Record<string, unknown>)['storage']
      return
    }
    Object.defineProperty(navigator, 'storage', original)
  }

  return status
}
