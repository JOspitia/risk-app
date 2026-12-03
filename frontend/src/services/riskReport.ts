import { downloadFile, errorFromResponse } from '@/api/client'

/** Existing application-level report detail choices. */
export type RiskReportType = 'general' | 'detailed'
/** File formats accepted by the report endpoint. */
export type RiskReportFormat = 'xlsx' | 'json' | 'csv'

/** Downloads a risk report and surfaces API errors through the shared client. */
export async function downloadRiskReport(
	type: RiskReportType,
	format: RiskReportFormat,
): Promise<void> {
  const reportType = type
  const path = `/api/v1/risks/reports?report_type=${reportType}&output_format=${format}`
	const response = await downloadFile(path)
	if (!response.ok) {
		let body: unknown
		try {
			body = await response.json()
		} catch {
			body = null
		}
		throw errorFromResponse(body, response.status)
	}
	const file = await response.blob()
	const url = URL.createObjectURL(file)
	const link = document.createElement('a')
	link.href = url
	link.download = `vulnerability-report-${type}.${format}`
	link.click()
	URL.revokeObjectURL(url)
}
