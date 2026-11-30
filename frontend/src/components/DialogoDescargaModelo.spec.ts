import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import DialogoDescargaModelo from '@/components/DialogoDescargaModelo.vue'

const MODELO = 'Llama 3.2 3B'
const BYTES = 2200 * 1024 * 1024

describe('DialogoDescargaModelo', () => {
  it('la descarga pide permiso: el dialogo dice el tamano, el tiempo y que es downloaded once', async () => {
    // CA-03: el dialogo explica el tamano, el tiempo estimado y que es una
    // sola vez, y la descarga no empieza hasta que se pulsa el boton.
    const wrapper = mount(DialogoDescargaModelo, {
      props: {
        abierto: true,
        nombreModelo: MODELO,
        bytesTotales: BYTES,
      },
    })

    const texto = wrapper.text()
    expect(texto).toContain(MODELO)
    expect(texto).toContain('2.2 GB')
    expect(texto).toContain('downloaded once')
    expect(texto).toContain('minutes')
    expect(texto).toContain('The document never leaves this device')

    // Nada se descarga hasta que se pulsa el boton.
    expect(wrapper.emitted('descargar')).toBeUndefined()
    await wrapper.find('#confirmar-descarga').trigger('click')
    expect(wrapper.emitted('descargar')).toHaveLength(1)
  })
})
