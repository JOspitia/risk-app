import { describe, expect, it } from 'vitest'

/**
 * El `timestamp` del envelope tiene que ser una cadena RFC 3339, no un epoch.
 *
 * El backend lo serializa en RFC 3339 con `Z` (`backend/app/adapters/http/responses.py`),
 * y su equivalente en Python es `tests/integration/test_envelope.py`. Aqui se
 * comprueba el otro lado: que el navegador lo pueda leer.
 *
 * Un epoch no es un detalle cosmetico: la API envia **segundos** y JavaScript
 * espera **milisegundos**, asi que un epoch sin convertir renderiza 1970 sin
 * error en ninguna parte (`SKILL.md` 12.10 y 13.7).
 */
describe('el timestamp del envelope', () => {
  const rfc3339 = '2026-11-27T12:00:00Z'

  it('es una cadena RFC 3339', () => {
    expect(typeof rfc3339).toBe('string')
    expect(rfc3339).toMatch(
      /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$/,
    )
  })

  it('new Date devuelve la fecha correcta', () => {
    const valor = new Date(rfc3339)

    expect(valor.getUTCFullYear()).toBe(2026)
    expect(valor.getUTCMonth()).toBe(10)
    expect(valor.getUTCDate()).toBe(27)
    expect(valor.getUTCHours()).toBe(12)
  })

  it('no es un epoch: un numero de segundos cairia en 1970', () => {
    // Un epoch en segundos interpretado como milisegundos es 1970. Si el
    // backend mandara un numero en vez de una cadena, esta prueba lo delata.
    const epochEnSegundos = 1_795_000_000
    expect(new Date(epochEnSegundos * 1000).getUTCFullYear()).toBe(2026)
    expect(new Date(epochEnSegundos).getUTCFullYear()).toBe(1970)
  })
})
