import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * El adaptador del model en el navegador (HU-07).
 *
 * Aqui se comprueba lo que decide el adaptador:
 *
 * - El cercado ```` ``` ```` que envuelve el JSON se limpia antes de
 *   interpretarlo (CE-07).
 * - El tiempo agotado **cierra el model** y el error lo dice (SP-04): el
 *   pipeline lo distingue de un error de validacion y no reintenta contra un
 *   model cerrado.
 *
 * WebLLM y el Web Worker van de mentira: lo que se prueba es el adaptador.
 */
const modelFalso = vi.hoisted(() => ({
  engine: {
    chat: {
      completions: {
        create: vi.fn(),
      },
    },
  },
  terminado: false,
}))

vi.mock('@mlc-ai/web-llm', () => ({
  CreateWebWorkerMLCEngine: vi.fn(async () => modelFalso.engine),
}))

import { AnalysisTimeoutError } from './analysisPipeline'
import { createWebLLMAnalysisEngine } from './webllmAnalysisEngine'

/** El Web Worker del model: aqui solo hace falta que se pueda cerrar. */
class WorkerFalso {
  terminate(): void {
    modelFalso.terminado = true
  }
}

const ESQUEMA = { type: 'object', properties: { resumen: { type: 'string' } } }

describe('createWebLLMAnalysisEngine', () => {
  beforeEach(() => {
    modelFalso.terminado = false
    modelFalso.engine.chat.completions.create.mockReset()
    vi.stubGlobal('Worker', WorkerFalso)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.useRealTimers()
  })

  it('removes output fences and returns the JSON', async () => {
    modelFalso.engine.chat.completions.create.mockResolvedValue({
      choices: [{ message: { content: '```json\n{"resumen": "un resumen"}\n```' } }],
    })

    const { model, cerrar } = await createWebLLMAnalysisEngine('modelo-de-prueba')
    const valor = await model.generarJson(
      [{ role: 'user', content: 'hola' }],
      ESQUEMA,
      0.1,
      100,
    )

    expect(valor).toEqual({ resumen: 'un resumen' })
    expect(modelFalso.engine.chat.completions.create.mock.calls[0]?.[0])
      .toMatchObject({ enable_thinking: false })
    cerrar()
  })

  it('retries schema-free JSON mode if WebLLM rejects structured output', async () => {
    modelFalso.engine.chat.completions.create
      .mockRejectedValueOnce('Error: failed to initialize json schema grammar')
      .mockResolvedValueOnce({ choices: [{ message: { content: '{"resumen":"un resumen"}' } }] })

    const { model, cerrar } = await createWebLLMAnalysisEngine('modelo-de-prueba')
    const valor = await model.generarJson(
      [{ role: 'user', content: 'Devuelve un objeto JSON con resumen.' }],
      ESQUEMA,
      0.1,
      100,
    )

    expect(valor).toEqual({ resumen: 'un resumen' })
    expect(modelFalso.engine.chat.completions.create).toHaveBeenCalledTimes(2)
    expect(modelFalso.engine.chat.completions.create.mock.calls[0]?.[0].response_format)
      .toEqual({ type: 'json_object', schema: JSON.stringify(ESQUEMA) })
    expect(modelFalso.engine.chat.completions.create.mock.calls[1]?.[0].response_format)
      .toEqual({ type: 'json_object' })
    cerrar()
  })

  it('uses text output if generic JSON mode also fails', async () => {
    modelFalso.engine.chat.completions.create
      .mockRejectedValueOnce('GrammarMatcherInitError: schema grammar initialization failed')
      .mockRejectedValueOnce('GrammarMatcherInitError: JSON grammar initialization failed')
      .mockResolvedValueOnce({ choices: [{ message: { content: '{"resumen":"un resumen"}' } }] })

    const { model, cerrar } = await createWebLLMAnalysisEngine('modelo-de-prueba')
    const valor = await model.generarJson(
      [{ role: 'user', content: 'Devuelve un objeto JSON con resumen.' }],
      ESQUEMA,
      0.1,
      100,
    )

    expect(valor).toEqual({ resumen: 'un resumen' })
    expect(modelFalso.engine.chat.completions.create).toHaveBeenCalledTimes(3)
    expect(modelFalso.engine.chat.completions.create.mock.calls[2]?.[0].response_format)
      .toEqual({ type: 'text' })
    expect(modelFalso.engine.chat.completions.create.mock.calls[2]?.[0].messages[0]?.content)
      .toContain(JSON.stringify(ESQUEMA))
    cerrar()
  })

  it('reports truncated JSON without exposing its content', async () => {
    modelFalso.engine.chat.completions.create.mockResolvedValue({
      choices: [{ message: { content: '{"resumen":' }, finish_reason: 'length' }],
      usage: { completion_tokens: 100 },
    })

    const { model, cerrar } = await createWebLLMAnalysisEngine('modelo-de-prueba')
    await expect(model.generarJson(
      [{ role: 'user', content: 'texto privado del documento' }],
      ESQUEMA,
      0.1,
      100,
    )).rejects.toThrow('Invalid JSON (finish_reason=length; tokens_salida=100/100; caracteres=11)')
    cerrar()
  })

  it('closes the model on timeout and reports the error', async () => {
    vi.useFakeTimers()
    // The model never responds.
    modelFalso.engine.chat.completions.create.mockImplementation(() => new Promise(() => {}))

    const { model } = await createWebLLMAnalysisEngine('modelo-de-prueba')
    const generacion = model.generarJson(
      [{ role: 'user', content: 'hola' }],
      ESQUEMA,
      0.1,
      100,
    )
    const espera = expect(generacion).rejects.toThrow(AnalysisTimeoutError)

    await vi.advanceTimersByTimeAsync(120_000)

    await espera
    // The worker was terminated: no model remains active on the device.
    expect(modelFalso.terminado).toBe(true)
  })
})
