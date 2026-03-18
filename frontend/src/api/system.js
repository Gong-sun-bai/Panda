import request from './request'

export function resetSystem(payload) {
  return request.post('/system/reset', payload, {
    timeout: 600000,
  })
}
