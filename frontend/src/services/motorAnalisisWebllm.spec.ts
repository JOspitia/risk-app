import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

/**
 * El adaptador del motor en el navegador (HU-07).
 *
 * Aqui se comprueba lo que decide el adaptador:
 *
 * - El cercado ```` ``` ```` que envuelve el JSON se limpia antes de
 *   interpretarlo (CE-07).
 * - El tiempo agotado **cierra el motor** y el error lo dice (SP-04): el
 *   pipeline lo distingue de un error de validacion y no reintenta contra un
 *   motor cerrado.
 *
 * WebLLM y el Web Worker van de mentira: lo que se prueba es el adaptador.
 */
const motorFalso = vi.hoisted(() => ({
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
  CreateWebWorkerMLCEngine: vi.fn(async () => motorFalso.engine),
}))

import { ErrorTiempoAgotado } from './pipelineAnalisis'
import { crearMotorAnalisisWebllm } from './motorAnalisisWebllm'

/** El Web Worker del motor: aqui solo hace falta que se pueda cerrar. */
class WorkerFalso {
  terminate(): void {
    motorFalso.terminado = true
  }
}

const ESQUEMA = { type: 'object', properties: { resumen: { type: 'string' } } }

describe('crearMotorAnalisisWebllm', () => {
  beforeEach(() => {
    motorFalso.terminado = false
    motorFalso.engine.chat.completions.create.mockReset()
    vi.stubGlobal('Worker', WorkerFalso)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.useRealTimers()
  })

  it('limpia el cercado del modelo y devuelve el JSON', async () => {
    motorFalso.engine.chat.completions.create.mockResolvedValue({
      choices: [{ message: { content: '```json\n{"resumen": "un resumen"}\n```' } }],
    })

    const { motor, cerrar } = await crearMotorAnalisisWebllm('modelo-de-prueba')
    const valor = await motor.generarJson(
      [{ role: 'user', content: 'hola' }],
      ESQUEMA,
      0.1,
      100,
    )

    expect(valor).toEqual({ resumen: 'un resumen' })
    expect(motorFalso.engine.chat.completions.create.mock.calls[0]?.[0])
      .toMatchObject({ enable_thinking: false })
    cerrar()
  })

  it('reintenta en modo JSON sin esquema si WebLLM rechaza la salida estructurada', async () => {
    motorFalso.engine.chat.completions.create
      .mockRejectedValueOnce('Error: failed to initialize json schema grammar')
      .mockResolvedValueOnce({ choices: [{ message: { content: '{"resumen":"un resumen"}' } }] })

    const { motor, cerrar } = await crearMotorAnalisisWebllm('modelo-de-prueba')
    const valor = await motor.generarJson(
      [{ role: 'user', content: 'Devuelve un objeto JSON con resumen.' }],
      ESQUEMA,
      0.1,
      100,
    )

    expect(valor).toEqual({ resumen: 'un resumen' })
    expect(motorFalso.engine.chat.completions.create).toHaveBeenCalledTimes(2)
    expect(motorFalso.engine.chat.completions.create.mock.calls[0]?.[0].response_format)
      .toEqual({ type: 'json_object', schema: JSON.stringify(ESQUEMA) })
    expect(motorFalso.engine.chat.completions.create.mock.calls[1]?.[0].response_format)
      .toEqual({ type: 'json_object' })
    cerrar()
  })

  it('usa salida de texto si tambien falla el matcher del modo JSON generico', async () => {
    motorFalso.engine.chat.completions.create
      .mockRejectedValueOnce('GrammarMatcherInitError: schema grammar initialization failed')
      .mockRejectedValueOnce('GrammarMatcherInitError: JSON grammar initialization failed')
      .mockResolvedValueOnce({ choices: [{ message: { content: '{"resumen":"un resumen"}' } }] })

    const { motor, cerrar } = await crearMotorAnalisisWebllm('modelo-de-prueba')
    const valor = await motor.generarJson(
      [{ role: 'user', content: 'Devuelve un objeto JSON con resumen.' }],
      ESQUEMA,
      0.1,
      100,
    )

    expect(valor).toEqual({ resumen: 'un resumen' })
    expect(motorFalso.engine.chat.completions.create).toHaveBeenCalledTimes(3)
    expect(motorFalso.engine.chat.completions.create.mock.calls[2]?.[0].response_format)
      .toEqual({ type: 'text' })
    expect(motorFalso.engine.chat.completions.create.mock.calls[2]?.[0].messages[0]?.content)
      .toContain(JSON.stringify(ESQUEMA))
    cerrar()
  })

  it('informa si la respuesta JSON fue truncada sin exponer el contenido', async () => {
    motorFalso.engine.chat.completions.create.mockResolvedValue({
      choices: [{ message: { content: '{"resumen":' }, finish_reason: 'length' }],
      usage: { completion_tokens: 100 },
    })

    const { motor, cerrar } = await crearMotorAnalisisWebllm('modelo-de-prueba')
    await expect(motor.generarJson(
      [{ role: 'user', content: 'texto privado del documento' }],
      ESQUEMA,
      0.1,
      100,
    )).rejects.toThrow('JSON invalido (finish_reason=length; tokens_salida=100/100; caracteres=11)')
    cerrar()
  })

  it('el tiempo agotado cierra el motor y el error lo dice', async () => {
    vi.useFakeTimers()
    // El modelo no responde nunca.
    motorFalso.engine.chat.completions.create.mockImplementation(() => new Promise(() => {}))

    const { motor } = await crearMotorAnalisisWebllm('modelo-de-prueba')
    const generacion = motor.generarJson(
      [{ role: 'user', content: 'hola' }],
      ESQUEMA,
      0.1,
      100,
    )
    const espera = expect(generacion).rejects.toThrow(ErrorTiempoAgotado)

    await vi.advanceTimersByTimeAsync(120_000)

    await espera
    // El worker se termino: no queda un motor vivo en el equipo.
    expect(motorFalso.terminado).toBe(true)
  })
})
