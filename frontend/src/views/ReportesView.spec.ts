import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const descargar = vi.hoisted(() => vi.fn())

vi.mock('@/services/informeRiesgos', () => ({ descargarInformeRiesgos: descargar }))

import ReportesView from '@/views/ReportesView.vue'

describe('ReportesView', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    descargar.mockResolvedValue(undefined)
  })

  it('presenta la exportacion en su propia pantalla y genera el formato seleccionado', async () => {
    const wrapper = mount(ReportesView)

    expect(wrapper.find('h1').text()).toBe('Reports')
    expect(wrapper.text()).toContain('Export report')
    expect(wrapper.text()).toContain('Reports include only vulnerabilities visible to your account.')
    await wrapper.get('button').trigger('click')
    await flushPromises()

    expect(descargar).toHaveBeenCalledWith('general', 'xlsx')
  })
})
