import { AnalysisTimeoutError, type AnalysisEngine } from './analysisPipeline'

type MotorWebLLM = {
  chat: {
    completions: {
      create(opciones: {
        messages: { role: 'system' | 'user'; content: string }[]
        temperature: number
        max_tokens: number
        enable_thinking: boolean
        response_format: { type: 'text' | 'json_object'; schema?: string }
      }): Promise<{
        choices?: { message?: { content?: string | null }; finish_reason?: string | null }[]
        usage?: { completion_tokens?: number }
      }>
    }
  }
}

/** Adapta la API local WebLLM al puerto de inferencia del pipeline. */
export async function createWebLLMAnalysisEngine(modeloId: string): Promise<{
  model: AnalysisEngine
  cerrar: () => void
}> {
  const { CreateWebWorkerMLCEngine } = await import('@mlc-ai/web-llm')
  const worker = new Worker(new URL('./webllm.worker.ts', import.meta.url), { type: 'module' })
  let workerCerrado = false
  const cerrar = (): void => {
    if (!workerCerrado) {
      worker.terminate()
      workerCerrado = true
    }
  }
  try {
    const engine = await CreateWebWorkerMLCEngine(worker, modeloId, { logLevel: 'WARN' })
    const model: AnalysisEngine = {
      async generarJson(messages, esquema, temperatura, maxTokens) {
        let temporizador: ReturnType<typeof setTimeout> | undefined
        const crearSolicitud = (formato: 'esquema' | 'json' | 'texto') =>
          (engine as unknown as MotorWebLLM).chat.completions.create({
            messages: formato === 'texto'
              ? messages.map((message, indice) => indice === 0
                ? { ...message, content: `${message.content}\nEsquema JSON requerido: ${JSON.stringify(esquema)}` }
                : message)
              : messages,
            temperature: temperatura,
            max_tokens: maxTokens,
            // Extraction requires JSON; Qwen3 reasoning tokens compete with
            // the response and may leave it truncated or unparsable.
            enable_thinking: false,
            response_format: formato === 'esquema'
              ? { type: 'json_object', schema: JSON.stringify(esquema) }
              : formato === 'json'
                ? { type: 'json_object' }
                : { type: 'text' },
          })
        const esRechazoDeFormato = (error: unknown): error is string =>
          typeof error === 'string' && /(grammar|schema|json|response format)/i.test(error)
        const generacion = crearSolicitud('esquema').catch(async (error: unknown) => {
          // JSON mode preserves automatic parsing when only schema validation fails.
          if (!esRechazoDeFormato(error)) throw error
          try {
            return await crearSolicitud('json')
          } catch (errorJson: unknown) {
            // Some models do not initialize a JSON matcher; the pipeline still
            // parses and validates the output before accepting it.
            if (!esRechazoDeFormato(errorJson)) throw errorJson
            return crearSolicitud('texto')
          }
        })
        const response = await Promise.race([
          generacion,
          new Promise<never>((_resolver, rechazar) => {
            temporizador = setTimeout(() => {
              cerrar()
              rechazar(new AnalysisTimeoutError(
                'The block exceeded the 2 minute limit and was cancelled. The engine closed and the analysis stopped at this block.',
              ))
            }, 120_000)
          }),
        ]).finally(() => {
          if (temporizador !== undefined) clearTimeout(temporizador)
        })
        const eleccion = response.choices?.[0]
        const contenido = eleccion?.message?.content
        if (!contenido) throw new Error('The engine returned no content.')
        const json = contenido.trim().replace(/^```(?:json)?\s*/i, '').replace(/\s*```$/, '')
        try {
          return JSON.parse(json) as unknown
        } catch {
          // Do not include model output: it could contain document information.
          const motivo = eleccion?.finish_reason ?? 'desconocido'
          const tokensSalida = response.usage?.completion_tokens
          const detailTokens = Number.isInteger(tokensSalida)
            ? `tokens_salida=${tokensSalida}/${maxTokens}; `
            : `max_tokens=${maxTokens}; `
          throw new Error(
            `Invalid JSON (finish_reason=${motivo}; ${detailTokens}caracteres=${json.length}).`,
          )
        }
      },
    }
    return { model, cerrar }
  } catch (error) {
    cerrar()
    throw error
  }
}
