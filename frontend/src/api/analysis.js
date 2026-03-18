import request from './request'

export function getTodaySummary() {
  return request.get('/analysis/today')
}

export function getHistory(params) {
  return request.get('/analysis/history', { params })
}

export function getReport(params = {}) {
  return request.get('/analysis/report', {
    params,
  })
}

export function getReportPdf(params = {}) {
  return request.get('/analysis/report/pdf', {
    params,
    responseType: 'blob',
  })
}
