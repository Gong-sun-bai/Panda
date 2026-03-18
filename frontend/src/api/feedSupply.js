import request from './request'

export function getFeedRecords(params = {}) {
  return request.get('/feed-supply/records', { params })
}
export function createFeedRecord(data) {
  return request.post('/feed-supply/records', data)
}
export function updateFeedRecord(id, data) {
  return request.put(`/feed-supply/records/${id}`, data)
}
export function deleteFeedRecord(id) {
  return request.delete(`/feed-supply/records/${id}`)
}
export function getInventory() {
  return request.get('/feed-supply/inventory')
}
