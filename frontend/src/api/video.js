import request from './request'

export function uploadVideo(formData, onProgress) {
  return request.post('/video/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 600000,
    onUploadProgress: onProgress,
  })
}

export function getTaskList(page = 1, pageSize = 20) {
  return request.get('/video/tasks', { params: { page, page_size: pageSize } })
}

export function getTaskStatus(taskId) {
  return request.get(`/video/tasks/${taskId}/status`)
}

export function getTask(taskId) {
  return request.get(`/video/tasks/${taskId}`)
}

export function getTaskResult(taskId) {
  return request.get(`/video/tasks/${taskId}/result`, {
    timeout: 600000,
  })
}

export function deleteTask(taskId) {
  return request.delete(`/video/tasks/${taskId}`)
}
