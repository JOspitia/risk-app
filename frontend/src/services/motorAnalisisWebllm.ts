import { ErrorTiempoAgotado, type MotorAnalisis } from './pipelineAnalisis'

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
export async function crearMotorAnalisisWebllm(modeloId: string): Promise<{
  motor: MotorAnalisis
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
    const motor: MotorAnalisis = {
      async generarJson(mensajes, esquema, temperatura, maxTokens) {
        let temporizador: ReturnType<typeof setTimeout> | undefined
        const crearSolicitud = (formato: 'esquema' | 'json' | 'texto') =>
          (engine as unknown as MotorWebLLM).chat.completions.create({
            messages: formato === 'texto'
              ? mensajes.map((mensaje, indice) => indice === 0
                ? { ...mensaje, content: `${mensaje.content}\nEsquema JSON requerido: ${JSON.stringify(esquema)}` }
                : mensaje)
              : mensajes,
            temperature: temperatura,
            max_tokens: maxTokens,
            // La extraccion requiere JSON; los tokens de razonamiento de Qwen3
            // compiten con la respuesta y pueden dejarla truncada o no parseable.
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
          // JSON mode conserva el parseo automatico cuando solo falla el esquema.
          if (!esRechazoDeFormato(error)) throw error
          try {
            return await crearSolicitud('json')
          } catch (errorJson: unknown) {
            // Algunos modelos no inicializan ningun matcher JSON; el pipeline
            // aun parsea y valida la salida antes de aceptarla.
            if (!esRechazoDeFormato(errorJson)) throw errorJson
            return crearSolicitud('texto')
          }
        })
        const respuesta = await Promise.race([
          generacion,
          new Promise<never>((_resolver, rechazar) => {
            temporizador = setTimeout(() => {
              cerrar()
              rechazar(new ErrorTiempoAgotado(
                'The block exceeded the 2 minute limit and was cancelled. The engine closed and the analysis stopped at this block.',
              ))
            }, 120_000)
          }),
        ]).finally(() => {
          if (temporizador !== undefined) clearTimeout(temporizador)
        })
        const eleccion = respuesta.choices?.[0]
        const contenido = eleccion?.message?.content
        if (!contenido) throw new Error('The engine returned no content.')
        const json = contenido.trim().replace(/^```(?:json)?\s*/i, '').replace(/\s*```$/, '')
        try {
          return JSON.parse(json) as unknown
        } catch {
          // No incluir la salida del modelo: podria contener informacion del documento.
          const motivo = eleccion?.finish_reason ?? 'desconocido'
          const tokensSalida = respuesta.usage?.completion_tokens
          const detalleTokens = Number.isInteger(tokensSalida)
            ? `tokens_salida=${tokensSalida}/${maxTokens}; `
            : `max_tokens=${maxTokens}; `
          throw new Error(
            `Invalid JSON (finish_reason=${motivo}; ${detalleTokens}caracteres=${json.length}).`,
          )
        }
      },
    }
    return { motor, cerrar }
  } catch (error) {
    cerrar()
    throw error
  }
}
