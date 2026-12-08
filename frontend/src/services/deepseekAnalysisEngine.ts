import { authenticatedRequest } from '@/api/client'

import type { AnalysisEngine } from './analysisPipeline'

/** Temporary adapter: the local API forwards prompts and text to DeepSeek. */
export function createDeepSeekAnalysisEngine(): { model: AnalysisEngine; close: () => void } {
  const model: AnalysisEngine = {
    async generateJson(messages, schema, temperature, maxTokens) {
      const system = messages.find((message) => message.role === 'system')
      const user = messages.find((message) => message.role === 'user')
      const response = await authenticatedRequest('/api/v1/inference/deepseek', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          model: 'deepseek-chat',
          messages: [
            { role: 'system', content: `${system?.content ?? ''}\nRequired JSON schema: ${JSON.stringify(schema)}` },
            { role: 'user', content: user?.content ?? '' },
          ],
          temperature: temperature,
          max_tokens: maxTokens,
        }),
      })
      if (!response.ok) {
        const detail = await response.text()
        throw new Error(`DeepSeek inference failed (${response.status}): ${detail.slice(0, 240)}`)
      }
      const envelope = (await response.json()) as {
        data?: { content?: string; finish_reason?: string | null; completion_tokens?: number | null }
      }
      const content = envelope.data?.content
      if (!content) throw new Error('DeepSeek returned no content.')
      const json = content.trim().replace(/^```(?:json)?\s*/i, '').replace(/\s*```$/, '')
      try {
        return JSON.parse(json) as unknown
      } catch {
        // Do not include model output: it could contain document information.
        // The reason is what the pipeline needs: a truncated answer is split
        // and inferred again with less text instead of being retried unchanged.
        const reason = envelope.data?.finish_reason ?? 'unknown'
        const outputTokens = envelope.data?.completion_tokens
        const detailTokens = Number.isInteger(outputTokens)
          ? `output_tokens=${outputTokens}/${maxTokens}; `
          : `max_tokens=${maxTokens}; `
        throw new Error(
          `Invalid JSON (finish_reason=${reason}; ${detailTokens}characters=${json.length}).`,
        )
      }
    },
  }
  return { model,close: () => undefined }
}
