import { beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * The DeepSeek adapter of the browser pipeline (ADR-94).
 *
 * What the adapter decides is checked here:
 *
 * - The ``` fence that wraps the JSON is removed before parsing it.
 * - An invalid answer reports **why** it is invalid, with the reason the
 *   provider sent: the pipeline splits the block when the answer was truncated
 *   instead of retrying the same truncated request.
 * - The error never carries the model output, which could contain document text.
 *
 * The API client is mocked: no request leaves the test.
 */
const api = vi.hoisted(() => ({ authenticatedRequest: vi.fn() }))

vi.mock('@/api/client', () => ({
  authenticatedRequest: api.authenticatedRequest,
}))

import { createDeepSeekAnalysisEngine } from './deepseekAnalysisEngine'

const SCHEMA = { type: 'object', properties: { summary: { type: 'string' } } }
const MESSAGES = [
  { role: 'system' as const, content: 'Return only valid JSON.' },
  { role: 'user' as const, content: 'private document text' },
]

/** The answer of the proxy with one completion. */
function answer(data: Record<string, unknown>): Response {
  return {
    ok: true,
    status: 200,
    json: async () => ({ success: true, data }),
    text: async () => JSON.stringify(data),
  } as unknown as Response
}

describe('createDeepSeekAnalysisEngine', () => {
  beforeEach(() => {
    api.authenticatedRequest.mockReset()
  })

  it('parses the completion of the proxy', async () => {
    api.authenticatedRequest.mockResolvedValue(
      answer({ content: '{"summary": "done"}', finish_reason: 'stop', completion_tokens: 12 }),
    )

    const { model } = createDeepSeekAnalysisEngine()

    await expect(model.generateJson(MESSAGES, SCHEMA, 0.1, 1536))
      .resolves.toEqual({ summary: 'done' })
  })

  it('removes the fence that wraps the JSON before parsing it', async () => {
    api.authenticatedRequest.mockResolvedValue(
      answer({ content: '```json\n{"summary": "done"}\n```', finish_reason: 'stop' }),
    )

    const { model } = createDeepSeekAnalysisEngine()

    await expect(model.generateJson(MESSAGES, SCHEMA, 0.1, 1536))
      .resolves.toEqual({ summary: 'done' })
  })

  it('reports a truncated answer so the pipeline can split the block', async () => {
    api.authenticatedRequest.mockResolvedValue(
      answer({ content: '{"summary": "cut', finish_reason: 'length', completion_tokens: 1536 }),
    )

    const { model } = createDeepSeekAnalysisEngine()

    await expect(model.generateJson(MESSAGES, SCHEMA, 0.1, 1536)).rejects.toThrow(
      /^Invalid JSON \(finish_reason=length; output_tokens=1536\/1536; characters=\d+\)\.$/,
    )
  })

  it('reports an unknown reason when the proxy sends none', async () => {
    api.authenticatedRequest.mockResolvedValue(answer({ content: 'not json at all' }))

    const { model } = createDeepSeekAnalysisEngine()

    await expect(model.generateJson(MESSAGES, SCHEMA, 0.1, 800)).rejects.toThrow(
      /^Invalid JSON \(finish_reason=unknown; max_tokens=800; characters=\d+\)\.$/,
    )
  })

  it('never includes the model output in the error', async () => {
    api.authenticatedRequest.mockResolvedValue(
      answer({ content: 'private document text', finish_reason: 'stop' }),
    )

    const { model } = createDeepSeekAnalysisEngine()
    const failure = await model.generateJson(MESSAGES, SCHEMA, 0.1, 1536).catch((error: unknown) => error)

    expect(failure).toBeInstanceOf(Error)
    expect((failure as Error).message).not.toContain('private document text')
  })

  it('fails when the proxy answers with an error', async () => {
    api.authenticatedRequest.mockResolvedValue({
      ok: false,
      status: 503,
      text: async () => 'DeepSeek inference failed (HTTPStatusError)',
    } as unknown as Response)

    const { model } = createDeepSeekAnalysisEngine()

    await expect(model.generateJson(MESSAGES, SCHEMA, 0.1, 1536)).rejects.toThrow(
      'DeepSeek inference failed (503)',
    )
  })
})
