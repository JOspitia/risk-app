/** Installs the Web Locks and Worker required by download tests. */
export function mockWebllmCoordination(): () => void {
  const locksDescriptor = Object.getOwnPropertyDescriptor(navigator, 'locks')
  const workerDescriptor = Object.getOwnPropertyDescriptor(globalThis, 'Worker')

  let queue = Promise.resolve()
  const manager = {
    request: (
      _name: string,
      _options: { mode: 'exclusive' },
      task: () => Promise<unknown>,
    ): Promise<unknown> => {
      const turn = queue.then(task)
      queue = turn.then(
        () => undefined,
        () => undefined,
      )
      return turn
    },
  }

  Object.defineProperty(navigator, 'locks', {
    configurable: true,
    value: manager,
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
