import request from './request'

export function getMonitorStatus() {
  return request.get('/monitor/status')
}
