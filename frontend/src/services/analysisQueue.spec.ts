import { beforeEach, describe, expect, it } from 'vitest'

import {
  completeQueuedDocument,
  getQueuedDocuments,
  enqueueDocument,
  getNextQueuedDocument,
} from '@/services/analysisQueue'

describe('analysisQueue', () => {
  beforeEach(() => localStorage.clear())

  it('preserves sequential order, removes duplicates, and advances on completion', () => {
    expect(enqueueDocument('doc-1')).toEqual(['doc-1'])
    expect(enqueueDocument('doc-2')).toEqual(['doc-1', 'doc-2'])
    expect(enqueueDocument('doc-1')).toEqual(['doc-1', 'doc-2'])

    expect(getNextQueuedDocument()).toBe('doc-1')
    expect(completeQueuedDocument('doc-1')).toBe('doc-2')
    expect(completeQueuedDocument('doc-2')).toBeNull()
    expect(getQueuedDocuments()).toEqual([])
  })

  it('does not remove a different document from the queue head', () => {
    enqueueDocument('doc-1')
    enqueueDocument('doc-2')

    expect(completeQueuedDocument('doc-2')).toBe('doc-1')
    expect(getQueuedDocuments()).toEqual(['doc-1', 'doc-2'])
  })
})
