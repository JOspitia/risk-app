import { afterEach, describe, expect, it, vi } from 'vitest'

import { downloadFile, errorFromResponse } from '@/api/client'
import { downloadRiskReport } from '@/services/riskReport'

vi.mock('@/api/client', () => ({
	downloadFile: vi.fn(),
	errorFromResponse: vi.fn((body: unknown, status: number) => new Error(`${status}:${String(body)}`)),
}))

describe('downloadRiskReport', () => {
	afterEach(() => {
		vi.restoreAllMocks()
	})

	it('preserves endpoint query values and downloads the generated file', async () => {
		const file = new Blob(['report'])
		const click = vi.fn()
		const createElement = vi.spyOn(document, 'createElement').mockReturnValue({
			href: '',
			download: '',
			click,
		} as unknown as HTMLAnchorElement)
		const createObjectURL = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:report')
		const revokeObjectURL = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
		vi.mocked(downloadFile).mockResolvedValue({
			ok: true,
			blob: async () => file,
		} as Response)

		await downloadRiskReport('detailed', 'xlsx')

		expect(downloadFile).toHaveBeenCalledWith('/api/v1/risks/reports?report_type=detailed&output_format=xlsx')
		expect(createElement).toHaveBeenCalledWith('a')
		expect(createObjectURL).toHaveBeenCalledWith(file)
		expect(click).toHaveBeenCalledOnce()
		expect(revokeObjectURL).toHaveBeenCalledWith('blob:report')
	})

	it('converts an API error response through the shared error mapper', async () => {
		const body = { success: false }
		vi.mocked(downloadFile).mockResolvedValue({
			ok: false,
			status: 403,
			json: async () => body,
		} as Response)

		await expect(downloadRiskReport('general', 'csv')).rejects.toThrow('403:[object Object]')
		expect(errorFromResponse).toHaveBeenCalledWith(body, 403)
	})
})
