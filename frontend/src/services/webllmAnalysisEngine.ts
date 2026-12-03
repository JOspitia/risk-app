import { AnalysisTimeoutError, type AnalysisEngine } from './analysisPipeline'

type WebLLMEngine = {
  chat: {
    completions: {
      create(options: {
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

/** Adapts the local WebLLM API to the pipeline's inference port. */
export async function createWebLLMAnalysisEngine(modelId: string): Promise<{
  model: AnalysisEngine
  close: () => void
}> {
  const { CreateWebWorkerMLCEngine } = await import('@mlc-ai/web-llm')
  const worker = new Worker(new URL('./webllm.worker.ts', import.meta.url), { type: 'module' })
  let workerClosed = false
  const close = (): void => {
    if (!workerClosed) {
      worker.terminate()
      workerClosed = true
    }
  }
  try {
    const engine = await CreateWebWorkerMLCEngine(worker, modelId, { logLevel: 'WARN' })
    const model: AnalysisEngine = {
      async generateJson(messages, schema, temperature, maxTokens) {
        let timer: ReturnType<typeof setTimeout> | undefined
        const createRequest = (format: 'schema' | 'json' | 'text') =>
          (engine as unknown as WebLLMEngine).chat.completions.create({
            messages: format === 'text'
              ? messages.map((message, index) => index === 0
                ? { ...message, content: `${message.content}\nRequired JSON schema: ${JSON.stringify(schema)}` }
                : message)
              : messages,
            temperature: temperature,
            max_tokens: maxTokens,
            // Extraction requires JSON; Qwen3 reasoning tokens compete with
            // the response and may leave it truncated or unparsable.
            enable_thinking: false,
            response_format: format === 'schema'
              ? { type: 'json_object', schema: JSON.stringify(schema) }
              : format === 'json'
                ? { type: 'json_object' }
                : { type: 'text' },
          })
        const isFormatRejection = (error: unknown): error is string =>
          typeof error === 'string' && /(grammar|schema|json|response format)/i.test(error)
        const generation = createRequest('schema').catch(async (error: unknown) => {
          // JSON mode preserves automatic parsing when only schema validation fails.
          if (!isFormatRejection(error)) throw error
          try {
            return await createRequest('json')
          } catch (jsonError: unknown) {
            // Some models do not initialize a JSON matcher; the pipeline still
            // parses and validates the output before accepting it.
            if (!isFormatRejection(jsonError)) throw jsonError
            return createRequest('text')
          }
        })
        const response = await Promise.race([
          generation,
          new Promise<never>((_resolve, reject) => {
            timer = setTimeout(() => {
              close()
              reject(new AnalysisTimeoutError(
                'The block exceeded the 2 minute limit and was cancelled. The engine closed and the analysis stopped at this block.',
              ))
            }, 120_000)
          }),
        ]).finally(() => {
          if (timer !== undefined) clearTimeout(timer)
        })
        const choice = response.choices?.[0]
        const content = choice?.message?.content
        if (!content) throw new Error('The engine returned no content.')
        const json = content.trim().replace(/^```(?:json)?\s*/i, '').replace(/\s*```$/, '')
        try {
          return JSON.parse(json) as unknown
        } catch {
          // Do not include model output: it could contain document information.
          const reason = choice?.finish_reason ?? 'unknown'
          const outputTokens = response.usage?.completion_tokens
          const detailTokens = Number.isInteger(outputTokens)
            ? `output_tokens=${outputTokens}/${maxTokens}; `
            : `max_tokens=${maxTokens}; `
          throw new Error(
            `Invalid JSON (finish_reason=${reason}; ${detailTokens}characters=${json.length}).`,
          )
        }
      },
    }
    return { model, close }
  } catch (error) {
    close()
    throw error
  }
}
