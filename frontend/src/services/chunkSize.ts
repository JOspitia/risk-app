/**
 * Derived chunk size.
 *
 * **Chunk size is calculated, not configured directly.** It comes from the
 * model context window, using the formula in `SKILL.md` 10.2.3:
 *
 * ```
 * pages_per_chunk = floor((context_window - reserved_tokens) / tokens_per_page)
 * ```
 *
 * The formula also exists in the backend, which **calculates and stores** the
 * value (CA-02). This copy lets the screen show the result immediately when
 * the model changes, without waiting for a save (HU-04, 7.2). Both copies
 * must keep the same values: if they diverge, the screen and database disagree.
 */

/** Tokens reserved for the instruction, schema, and output. */
export const RESERVED_TOKENS = 1200

/** Estimated tokens per page. */
export const TOKENS_PER_PAGE = 900

/**
 * Number of pages per chunk that fit in a context window.
 *
 * With a 4096-token window: **3 pages per chunk**.
 */
export function pagesPerChunk(contextWindow: number): number {
  const availableTokens = contextWindow - RESERVED_TOKENS
  if (availableTokens <= 0) {
    return 1
  }
  return Math.max(1, Math.floor(availableTokens / TOKENS_PER_PAGE))
}

/**
 * Explains how the chunk size is derived.
 *
 * The user sees more than the number: they see how it was derived. A 10-page
 * chunk does not fit a 4K model window; the symptom is not "the chunk is too
 * large" but that the model returns garbage (HU-04, section 1).
 */
export function getChunkSizeReason(contextWindow: number): string {
  const availableTokens = contextWindow - RESERVED_TOKENS
  return (
    `${contextWindow} context-window tokens minus ${RESERVED_TOKENS} reserved tokens ` +
    `leaves ${availableTokens} tokens. At ${TOKENS_PER_PAGE} tokens per page, ` +
    `that fits ${pagesPerChunk(contextWindow)} pages per chunk.`
  )
}
