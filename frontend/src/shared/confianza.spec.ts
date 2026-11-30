import { describe, expect, it } from 'vitest'

import { etiquetaConfianza } from './confianza'

describe('etiquetaConfianza', () => {
  it.each([
    ['alta', 'High'],
    ['media', 'Medium'],
    ['baja', 'Low'],
    ['high', 'High'],
  ])('maps %s to %s', (valor, esperado) => {
    expect(etiquetaConfianza(valor)).toBe(esperado)
  })
})
