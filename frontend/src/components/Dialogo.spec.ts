import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import Dialogo from '@/components/Dialogo.vue'

describe('Dialogo', () => {
  it('muestra el titulo y el contenido cuando esta abierto', () => {
    const wrapper = mount(Dialogo, {
      props: { abierto: true, titulo: 'Desactivar la cuenta' },
      slots: { default: '<p>La cuenta dejara de poder entrar.</p>' },
    })

    expect(wrapper.text()).toContain('Desactivar la cuenta')
    expect(wrapper.text()).toContain('La cuenta dejara de poder entrar.')
    expect(wrapper.find('[role="dialog"]').attributes('aria-modal')).toBe('true')
    expect(wrapper.find('[role="dialog"]').classes()).toContain('max-h-[calc(100dvh-2rem)]')
    expect(wrapper.find('[role="dialog"] > div').classes()).toContain('overflow-y-auto')
  })

  it('Escape lo cierra', async () => {
    const wrapper = mount(Dialogo, {
      props: { abierto: true, titulo: 'Desactivar la cuenta' },
    })

    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await flushPromises()

    expect(wrapper.emitted('cerrar')).toHaveLength(1)
  })
})
