import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setToken } from '@/api/client'
import { useModelStore } from '@/stores/model'

describe('model store', () => {
  let requests: Request[] = []

  beforeEach(() => {
    setActivePinia(createPinia())
    setToken('test-token')
    requests = []
    vi.stubGlobal(
      'fetch',
      vi.fn(async (request: Request) => {
        requests.push(request)
        return new Response(
          JSON.stringify({
            success: true,
            message: 'Configuration saved',
            data: null,
            errors: null,
            timestamp: '2026-12-02T12:00:00Z',
          }),
          { status: 200, headers: { 'Content-Type': 'application/json' } },
        )
      }),
    )
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    setToken(null)
  })

  it('sends the API scope and execution mode in English', async () => {
    const store = useModelStore()
    await store.guardar({
      ambito: 'usuario',
      modelo: 'Llama-3.2-3B-Instruct-q4f16_1-MLC',
      ventana_contexto: 4096,
      overlap_paginas: 1,
      temperatura: 0.1,
    })

    expect(requests).toHaveLength(1)
    expect(await requests[0]?.json()).toEqual({
      scope: 'user',
      model: 'Llama-3.2-3B-Instruct-q4f16_1-MLC',
      execution_mode: 'browser_local',
      context_window: 4096,
      overlap_pages: 1,
      temperature: 0.1,
    })
  })
})
