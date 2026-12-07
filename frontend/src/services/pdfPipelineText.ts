/**
 * The text extraction of a PDF, without the browser plumbing.
 *
 * This module holds the **pure** part of the ETL: it reads the pages of a
 * PDF and returns their text. It is imported by two callers:
 *
 * - `workers/etl.worker.ts`, which is where the extraction runs in the
 *   product (Gate 7 of `CHECKLIST.md`).
 * - `services/pdfPipeline.ts`, which uses it only when the browser does not
 *   support Web Workers.
 *
 * Keeping it apart from the worker plumbing is what makes both paths share
 * one implementation: the pages, the errors, and the cleanup of repeated
 * headers and footers are the same in the worker and outside it.
 */

import { getDocument, GlobalWorkerOptions } from 'pdfjs-dist'
import pdfWorker from 'pdfjs-dist/build/pdf.worker.min.mjs?url'

import { removeRepeatedHeadersAndFooters } from './textPipeline'

GlobalWorkerOptions.workerSrc = pdfWorker

/**
 * Page text, including its original line breaks.
 *
 * `pdf.js` returns text items from a line and marks its end with `hasEOL`.
 * Without that break, a word split by the page layout ("Ries-" + "go") is
 * joined with a space and the text cleanup cannot resolve it (D7).
 */
export function getPageText(content: { items: readonly unknown[] }): string {
  let text = ''
  for (const element of content.items) {
    if (typeof element !== 'object' || element === null) continue
    const item = element as { str?: unknown; hasEOL?: unknown }
    const part = typeof item.str === 'string' ? item.str : ''
    if (part !== '') {
      text += text === '' ? part : ` ${part}`
    }
    if (item.hasEOL === true) {
      text += '\n'
    }
  }
  return text
}

/** Extracts text page by page in the browser; PDF bytes are never sent to the API. */
export async function extractPagesFromDocument(file: File): Promise<string[]> {
  const task = getDocument({ data: new Uint8Array(await file.arrayBuffer()) })
  const pdf = await task.promise
  try {
    const pages: string[] = []
    for (let pageNumber = 1; pageNumber <= pdf.numPages; pageNumber += 1) {
      const page = await pdf.getPage(pageNumber)
      const content = await page.getTextContent()
      pages.push(getPageText(content))
    }
    if (!pages.some((page) => page.trim())) {
      throw new Error('This document has no selectable text. It needs an OCR that is not available yet.')
    }
    // Repeated headers and footers are not document content.
    return removeRepeatedHeadersAndFooters(pages)
  } finally {
    await task.destroy()
  }
}
