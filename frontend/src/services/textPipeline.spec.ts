import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'

import { describe, expect, it } from 'vitest'

import { cleanPageText, createTextBlocks, removeRepeatedHeadersAndFooters } from './textPipeline'

type GoldenCase = {
  name: string
  total_pages: number
  pages_per_chunk: number
  overlap: number
  ranges: number[][]
}

const cases = JSON.parse(
  readFileSync(resolve(process.cwd(), '../shared/chunking-cases.json'), 'utf8'),
) as GoldenCase[]

describe('textPipeline', () => {
  it.each(cases)('matches the golden case: $name', (goldenCase) => {
    const pages = Array.from({ length: goldenCase.total_pages }, (_, index) => `Page text ${index + 1}`)
    const blocks = createTextBlocks(pages, goldenCase.pages_per_chunk, goldenCase.overlap)
    expect(blocks.map(({ startPage, endPage }) => [startPage, endPage])).toEqual(
      goldenCase.ranges,
    )
  })

  it('removes hyphenation, control characters, and repeated whitespace', () => {
    expect(cleanPageText('Detec-\n ted\u0000   risk')).toBe('Detected risk')
  })

  it('detects the outline when text contains no line breaks', () => {
    // PDF.js does not always include the line break.
    expect(cleanPageText('Detec- ted risk')).toBe('Detected risk')
  })

  it('removes repeated headers and footers', () => {
    const pages = [
      'CONFIDENTIAL\nText of chapter one\nPage 1 of 10',
      'CONFIDENTIAL\nText of chapter two\nPage 2 of 10',
      'CONFIDENTIAL\nText of chapter three\nPage 3 of 10',
    ]

    const cleanedPages = removeRepeatedHeadersAndFooters(pages)

    expect(cleanedPages).toEqual([
      'Text of chapter one',
      'Text of chapter two',
      'Text of chapter three',
    ])
  })

  it('keeps a line that appears only once', () => {
    const pages = ['CONFIDENTIAL\nText of chapter one', 'CONFIDENTIAL\nText of chapter two']

    expect(removeRepeatedHeadersAndFooters(pages)[0]).toBe('Text of chapter one')
  })

  it('fails when every page has no text', () => {
    expect(() => createTextBlocks(['  ', '\u0000'], 3, 1)).toThrow(/has no selectable text/)
  })

  it('rejects an overlap that would prevent progress', () => {
    expect(() => createTextBlocks(['a', 'b'], 1, 1)).toThrow(/overlap/)
  })
})
