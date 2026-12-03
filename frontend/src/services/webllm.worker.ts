/** WebLLM runs in a dedicated worker so the timeout can cancel it. */
import { WebWorkerMLCEngineHandler } from '@mlc-ai/web-llm'

const handler = new WebWorkerMLCEngineHandler()

self.onmessage = (message: MessageEvent) => {
  handler.onmessage(message)
}
