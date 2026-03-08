import request from './request'

export function getAlerts(params) {
  return request.get('/alerts', { params })
}
export function acknowledgeAlert(id) {
  return request.put(`/alerts/${id}/acknowledge`)
}
export function getUnreadCount() {
  return request.get('/alerts/unread-count')
}
