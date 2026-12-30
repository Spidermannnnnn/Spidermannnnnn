import request from '@/utils/request'

export function getCanvasList(params = {}) {
  return request.get('/canvas', { params })
}

export function getCanvasDetailApi(id) {
  return request.get(`/canvas/${id}`)
}

export function createCanvasApi(data) {
  return request.post('/canvas', data)
}

export function saveCanvasApi(id, data) {
  return request.put(`/canvas/${id}/save`, data)
}

export function deleteCanvasApi(id) {
  return request.delete(`/canvas/${id}`)
}
