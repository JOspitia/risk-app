import { beforeEach, describe, expect, it } from 'vitest'

import {
  completarDocumentoEnCola,
  documentosEnCola,
  encolarDocumento,
  siguienteDocumentoEnCola,
} from '@/services/colaAnalisis'

describe('colaAnalisis', () => {
  beforeEach(() => localStorage.clear())

  it('conserva orden secuencial, elimina duplicados y avanza al completar', () => {
    expect(encolarDocumento('doc-1')).toEqual(['doc-1'])
    expect(encolarDocumento('doc-2')).toEqual(['doc-1', 'doc-2'])
    expect(encolarDocumento('doc-1')).toEqual(['doc-1', 'doc-2'])

    expect(siguienteDocumentoEnCola()).toBe('doc-1')
    expect(completarDocumentoEnCola('doc-1')).toBe('doc-2')
    expect(completarDocumentoEnCola('doc-2')).toBeNull()
    expect(documentosEnCola()).toEqual([])
  })

  it('no quita de la cabeza un documento distinto del completado', () => {
    encolarDocumento('doc-1')
    encolarDocumento('doc-2')

    expect(completarDocumentoEnCola('doc-2')).toBe('doc-1')
    expect(documentosEnCola()).toEqual(['doc-1', 'doc-2'])
  })
})
