import { authenticatedRequest } from '@/api/client'

import type { AnalysisEngine } from './analysisPipeline'

/** Adaptador temporal: la API local reenvia prompts y texto a DeepSeek. */
export function createDeepSeekAnalysisEngine(): { model: AnalysisEngine; cerrar: () => void } {
  const model: AnalysisEngine = {
    async generarJson(messages, esquema, temperatura, maxTokens) {
      const system = messages.find((message) => message.role === 'system')
      const user = messages.find((message) => message.role === 'user')
      const response = await authenticatedRequest('/api/v1/inference/deepseek', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          model: 'deepseek-chat',
          messages: [
            { role: 'system', content: `${system?.content ?? ''}\nRequired JSON schema: ${JSON.stringify(esquema)}` },
            { role: 'user', content: user?.content ?? '' },
          ],
          temperature: temperatura,
          max_tokens: maxTokens,
        }),
      })
      if (!response.ok) {
        const detail = await response.text()
        throw new Error(`DeepSeek inference failed (${response.status}): ${detail.slice(0, 240)}`)
      }
      const envelope = (await response.json()) as { data?: { content?: string } }
      const content = envelope.data?.content
      if (!content) throw new Error('DeepSeek returned no content.')
      try {
        return JSON.parse(content) as unknown
      } catch {
        throw new Error(`Invalid JSON from DeepSeek (characters=${content.length}).`)
      }
    },
  }
  return { model,cerrar: () => undefined }
}
