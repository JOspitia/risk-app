const QUEUE_STORAGE_KEY = 'riskapp.analysis-queue'

/** The local queue stores identifiers only, never files or extracted text. */
export function getQueuedDocuments(): string[] {
  try {
    const storedQueue: unknown = JSON.parse(localStorage.getItem(QUEUE_STORAGE_KEY) ?? '[]')
    if (!Array.isArray(storedQueue) || !storedQueue.every((id) => typeof id === 'string')) return []
    return storedQueue
  } catch {
    return []
  }
}

/** Adds to the end, preserves arrival order, and avoids duplicate documents. */
export function enqueueDocument(documentId: string): string[] {
  const queue = getQueuedDocuments()
  if (!queue.includes(documentId)) queue.push(documentId)
  localStorage.setItem(QUEUE_STORAGE_KEY, JSON.stringify(queue))
  return queue
}

/** Removes only the completed head and returns the next document. */
export function completeQueuedDocument(documentId: string): string | null {
  const queue = getQueuedDocuments()
  if (queue[0] !== documentId) return queue[0] ?? null
  queue.shift()
  localStorage.setItem(QUEUE_STORAGE_KEY, JSON.stringify(queue))
  return queue[0] ?? null
}

export function getNextQueuedDocument(): string | null {
  return getQueuedDocuments()[0] ?? null
}
