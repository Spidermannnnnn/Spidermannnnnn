import request from '@/utils/request'
export function uploadMaterial(formData: FormData) {
  return request.post('/material/upload', formData, { headers: { 'Content-Type': 'multipart/form-data' } })
}
export function getMaterialList(params: any) {
  return request.get('/material/list', { params })
}
export function delMaterial(id: number) {
  return request.delete(`/material/${id}`)
}

