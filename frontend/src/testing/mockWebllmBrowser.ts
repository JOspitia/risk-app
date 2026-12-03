/** Installs the Web Locks and Worker required by download tests. */
export function mockWebllmCoordination(): () => void {
  const locksDescriptor = Object.getOwnPropertyDescriptor(navigator, 'locks')
  const workerDescriptor = Object.getOwnPropertyDescriptor(globalThis, 'Worker')

  let cola = Promise.resolve()
  const gestor = {
    request: (
      _nombre: string,
      _opciones: { mode: 'exclusive' },
      tarea: () => Promise<unknown>,
    ): Promise<unknown> => {
      const turno = cola.then(tarea)
      cola = turno.then(
        () => undefined,
        () => undefined,
      )
      return turno
    },
  }

  Object.defineProperty(navigator, 'locks', {
    configurable: true,
    value: gestor,
  })
  Object.defineProperty(globalThis, 'Worker', {
    configurable: true,
      value: class MockWorker {
      terminate(): void {}
    },
  })

  return () => {
    if (locksDescriptor === undefined) {
      Reflect.deleteProperty(navigator, 'locks')
    } else {
      Object.defineProperty(navigator, 'locks', locksDescriptor)
    }
    if (workerDescriptor === undefined) {
      Reflect.deleteProperty(globalThis, 'Worker')
    } else {
      Object.defineProperty(globalThis, 'Worker', workerDescriptor)
    }
  }
}
