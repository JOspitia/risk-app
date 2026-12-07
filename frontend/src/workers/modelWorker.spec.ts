import { describe, expect, it, vi, beforeEach, afterEach } from 'vitest'

/**
 * The model runs in a Web Worker (Gate 7 of `CHECKLIST.md`).
 *
 * The engine is created **with a worker**, not with a function: the
 * inference happens in that worker, and the interface thread only carries
 * the request and the answer. This test verifies that the engine receives a
 * worker and that the request reaches it.
 *
 * The engine package is mocked: this verifies the decision of the
 * application, not the engine.
 */
const engine = vi.hoisted(() => ({
  worker: undefined as unknown,
}))

vi.mock('@mlc-ai/web-llm', () => ({
  CreateWebWorkerMLCEngine: vi.fn(async (worker: unknown) => {
    engine.worker = worker
    return {
      chat: {
        completions: {
          create: async (options: { messages: { role: string; content: string }[] }) => {
            const target = worker as FakeWorker
            target.postMessage({ messages: options.messages })
            const answer = await new Promise<{ content: string }>((resolve) => {
              target.onreply = (value) => resolve(value)
            })
            return {
              choices: [{ message: { content: answer.content }, finish_reason: 'stop' }],
              usage: { completion_tokens: 12 },
            }
          },
        },
      },
    }
  }),
}))

/** A worker that answers with a JSON answer, as the engine does. */
class FakeWorker {
  static instances: FakeWorker[] = []
  onmessage: ((event: MessageEvent) => void) | null = null
  onreply: ((value: { content: string }) => void) | null = null
  posted: unknown[] = []
  terminated = false

  constructor(readonly url: string | URL, readonly options?: WorkerOptions) {
    FakeWorker.instances.push(this)
  }

  postMessage(message: unknown): void {
    this.posted.push(message)
    setTimeout(() => {
      this.onreply?.({ content: '{"summary":"A summary.","risks":[]}' })
    }, 0)
  }

  terminate(): void {
    this.terminated = true
  }
}

import { createWebLLMAnalysisEngine } from '@/services/webllmAnalysisEngine'

describe('the model in a Web Worker', () => {
  beforeEach(() => {
    FakeWorker.instances = []
    engine.worker = undefined
    vi.stubGlobal('Worker', FakeWorker)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('creates the engine with a worker instead of running it in the interface thread', async () => {
    const { close } = await createWebLLMAnalysisEngine('model-id')

    // The engine received a worker: the inference happens in that thread.
    expect(engine.worker).toBeInstanceOf(FakeWorker)
    expect(FakeWorker.instances).toHaveLength(1)
    expect(String(FakeWorker.instances[0]?.url)).toContain('webllm.worker')

    close()
    expect(FakeWorker.instances[0]?.terminated).toBe(true)
  })

  it('carries the inference request through the worker', async () => {
    const { model } = await createWebLLMAnalysisEngine('model-id')

    const value = await model.generateJson(
      [{ role: 'user', content: 'Extract the risks.' }],
      { type: 'object' },
      0.1,
      100,
    )

    expect(value).toEqual({ summary: 'A summary.', risks: [] })
    // The request reached the worker: it did not run in the interface thread.
    expect(FakeWorker.instances[0]?.posted.length).toBeGreaterThan(0)
  })
})
