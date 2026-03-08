import request from './request'

export function getTodaySummary() {
  return request.get('/analysis/today')
}

export function getHistory(params) {
  return request.get('/analysis/history', { params })
}

export function getReport(reportType = 'weekly', refDate = null) {
  return request.get('/analysis/report', {
    params: { report_type: reportType, ref_date: refDate },
  })
}
