/** Pure ETL operations validated against shared golden cases. */

export type TextBlock = {
  indice: number
  paginaInicio: number
  paginaFin: number
  texto: string
}

/**
 * Number of lines on each page treated as a header or footer.
 *
 * Only the first and last two lines are checked: a repeated line in the body
 * is content, not a header.
 */
const HEADER_FOOTER_LINES = 2

/**
 * Normalize control characters and whitespace without retaining document text in logs or telemetry.
 *
 * Remove soft hyphens with or without a line break: "Ris-\nky" and
 * "Ris- ky" are the same split word, and `pdf.js` does not always include
 * the line break (D7).
 */
export function cleanPageText(text: string): string {
  return text
    // eslint-disable-next-line no-control-regex -- remove control characters from extracted text.
    .replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/g, ' ')
    .replace(/-\s*(?=\p{Ll})/gu, '')
    .replace(/[\t\f\v ]+/g, ' ')
    .replace(/\s*\n\s*/g, ' ')
    .trim()
}

/**
 * Normalize a line for comparison with equivalent lines on other pages.
 *
 * Replace numbers with `#`: "Page 12 of 100" and "Page 13 of 100" are
 * the same footer with a different number.
 */
function normalizeLine(line: string): string {
  return line.replace(/\d+/g, '#')
}

/**
 * Remove repeated headers and footers.
 *
 * "CONFIDENTIAL" and "Page 12 of 100" are page markings, not content.
 * Leaving them in the text makes the model read them as part of the document
 * (HU-07, step 3).
 *
 * Only lines at the top or bottom of a page are removed, and only when they
 * repeat on most pages. A line appearing twice in a short document is content,
 * not a header.
 */
export function removeRepeatedHeadersAndFooters(pages: readonly string[]): string[] {
  const linesByPage = pages.map((page) =>
    page
      .split('\n')
       .map((line) => line.trim())
       .filter((line) => line !== ''),
  )

  const counts = new Map<string, number>()
  for (const lines of linesByPage) {
    const candidates = new Set<string>([
      ...lines.slice(0, HEADER_FOOTER_LINES),
      ...lines.slice(-HEADER_FOOTER_LINES),
    ])
    for (const line of candidates) {
      const key = normalizeLine(line)
      counts.set(key, (counts.get(key) ?? 0) + 1)
    }
  }

  // A single page cannot contain repeated page furniture.
  const minimumCount = Math.max(2, Math.ceil(linesByPage.length / 2))
  const repeated = new Set(
    [...counts.entries()]
      .filter(([, count]) => count >= minimumCount)
      .map(([key]) => key),
  )
  if (repeated.size === 0) {
    return [...pages]
  }

  return linesByPage.map((lines) =>
    lines.filter((line) => !repeated.has(normalizeLine(line))).join('\n'),
  )
}

/** Generate inclusive 1-based ranges; overlap must not create an infinite loop. */
export function createTextBlocks(
  pages: readonly string[],
  pagesPerBlock: number,
  overlap: number,
): TextBlock[] {
  if (pages.length < 1) throw new Error('The document must have at least one page.')
  if (!Number.isInteger(pagesPerBlock) || pagesPerBlock < 1) {
    throw new Error('The block size must be positive.')
  }
  if (!Number.isInteger(overlap) || overlap < 0 || overlap >= pagesPerBlock) {
    throw new Error('The overlap must be smaller than the block size.')
  }

  const cleanedPages = pages.map(cleanPageText)
  if (!cleanedPages.some((page) => page.length > 0)) {
    throw new Error('This document has no selectable text. It needs an OCR that is not available yet.')
  }

  const blocks: TextBlock[] = []
  let start = 0
  while (start < cleanedPages.length) {
    const end = Math.min(start + pagesPerBlock, cleanedPages.length)
    blocks.push({
      indice: blocks.length,
      paginaInicio: start + 1,
      paginaFin: end,
      texto: cleanedPages.slice(start, end).filter(Boolean).join('\n'),
    })
    if (end === cleanedPages.length) break
    start = end - overlap
  }
  return blocks
}
