/** Instala los Web Locks y el Worker que exigen las pruebas de descarga. */
export function simularCoordinacionWebllm(): () => void {
  const descriptorBloqueos = Object.getOwnPropertyDescriptor(navigator, 'locks')
  const descriptorWorker = Object.getOwnPropertyDescriptor(globalThis, 'Worker')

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
    value: class WorkerSimulado {
      terminate(): void {}
    },
  })

  return () => {
    if (descriptorBloqueos === undefined) {
      Reflect.deleteProperty(navigator, 'locks')
    } else {
      Object.defineProperty(navigator, 'locks', descriptorBloqueos)
    }
    if (descriptorWorker === undefined) {
      Reflect.deleteProperty(globalThis, 'Worker')
    } else {
      Object.defineProperty(globalThis, 'Worker', descriptorWorker)
    }
  }
}
