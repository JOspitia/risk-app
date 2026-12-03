import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * The browser model adapter (HU-07).
 *
 * What the adapter decides is checked here:
 *
 * - The ```` ``` ```` fence that wraps the JSON is removed before parsing it
 *   (CE-07).
 * - A timeout **closes the model** and the error says so (SP-04): the pipeline
 *   distinguishes it from a validation error and does not retry against a
 *   closed model.
 *
 * WebLLM and the Web Worker are faked: what is tested is the adapter.
 */
const fakeModel = vi.hoisted(() => ({
  engine: {
    chat: {
      completions: {
        create: vi.fn(),
      },
    },
  },
  terminated: false,
}))

vi.mock('@mlc-ai/web-llm', () => ({
  CreateWebWorkerMLCEngine: vi.fn(async () => fakeModel.engine),
}))

import { AnalysisTimeoutError } from './analysisPipeline'
import { createWebLLMAnalysisEngine } from './webllmAnalysisEngine'

/** The model Web Worker: here it only has to be terminable. */
class FakeWorker {
  terminate(): void {
    fakeModel.terminated = true
  }
}

const SCHEMA = { type: 'object', properties: { summary: { type: 'string' } } }

describe('createWebLLMAnalysisEngine', () => {
  beforeEach(() => {
    fakeModel.terminated = false
    fakeModel.engine.chat.completions.create.mockReset()
    vi.stubGlobal('Worker', FakeWorker)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.useRealTimers()
  })

  it('removes output fences and returns the JSON', async () => {
    fakeModel.engine.chat.completions.create.mockResolvedValue({
      choices: [{ message: { content: '```json\n{"summary": "a summary"}\n```' } }],
    })

    const { model, close } = await createWebLLMAnalysisEngine('test-model')
    const value = await model.generateJson(
      [{ role: 'user', content: 'hello' }],
      SCHEMA,
      0.1,
      100,
    )

    expect(value).toEqual({ summary: 'a summary' })
    expect(fakeModel.engine.chat.completions.create.mock.calls[0]?.[0])
      .toMatchObject({ enable_thinking: false })
    close()
  })

  it('retries schema-free JSON mode if WebLLM rejects structured output', async () => {
    fakeModel.engine.chat.completions.create
      .mockRejectedValueOnce('Error: failed to initialize json schema grammar')
      .mockResolvedValueOnce({ choices: [{ message: { content: '{"summary":"a summary"}' } }] })

    const { model, close } = await createWebLLMAnalysisEngine('test-model')
    const value = await model.generateJson(
      [{ role: 'user', content: 'Return a JSON object with a summary.' }],
      SCHEMA,
      0.1,
      100,
    )

    expect(value).toEqual({ summary: 'a summary' })
    expect(fakeModel.engine.chat.completions.create).toHaveBeenCalledTimes(2)
    expect(fakeModel.engine.chat.completions.create.mock.calls[0]?.[0].response_format)
      .toEqual({ type: 'json_object', schema: JSON.stringify(SCHEMA) })
    expect(fakeModel.engine.chat.completions.create.mock.calls[1]?.[0].response_format)
      .toEqual({ type: 'json_object' })
    close()
  })

  it('uses text output if generic JSON mode also fails', async () => {
    fakeModel.engine.chat.completions.create
      .mockRejectedValueOnce('GrammarMatcherInitError: schema grammar initialization failed')
      .mockRejectedValueOnce('GrammarMatcherInitError: JSON grammar initialization failed')
      .mockResolvedValueOnce({ choices: [{ message: { content: '{"summary":"a summary"}' } }] })

    const { model, close } = await createWebLLMAnalysisEngine('test-model')
    const value = await model.generateJson(
      [{ role: 'user', content: 'Return a JSON object with a summary.' }],
      SCHEMA,
      0.1,
      100,
    )

    expect(value).toEqual({ summary: 'a summary' })
    expect(fakeModel.engine.chat.completions.create).toHaveBeenCalledTimes(3)
    expect(fakeModel.engine.chat.completions.create.mock.calls[2]?.[0].response_format)
      .toEqual({ type: 'text' })
    expect(fakeModel.engine.chat.completions.create.mock.calls[2]?.[0].messages[0]?.content)
      .toContain(JSON.stringify(SCHEMA))
    close()
  })

  it('reports truncated JSON without exposing its content', async () => {
    fakeModel.engine.chat.completions.create.mockResolvedValue({
      choices: [{ message: { content: '{"summary":' }, finish_reason: 'length' }],
      usage: { completion_tokens: 100 },
    })

    const { model, close } = await createWebLLMAnalysisEngine('test-model')
    await expect(model.generateJson(
      [{ role: 'user', content: 'private document text' }],
      SCHEMA,
      0.1,
      100,
    )).rejects.toThrow('Invalid JSON (finish_reason=length; output_tokens=100/100; characters=11)')
    close()
  })

  it('closes the model on timeout and reports the error', async () => {
    vi.useFakeTimers()
    // The model never responds.
    fakeModel.engine.chat.completions.create.mockImplementation(() => new Promise(() => {}))

    const { model } = await createWebLLMAnalysisEngine('test-model')
    const generation = model.generateJson(
      [{ role: 'user', content: 'hello' }],
      SCHEMA,
      0.1,
      100,
    )
    const pending = expect(generation).rejects.toThrow(AnalysisTimeoutError)

    await vi.advanceTimersByTimeAsync(120_000)

    await pending
    // The worker was terminated: no model remains active on the device.
    expect(fakeModel.terminated).toBe(true)
  })
})
