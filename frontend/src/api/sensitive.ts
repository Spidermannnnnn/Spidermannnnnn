import request from '@/utils/request'

export function getSensitiveList(params: any) {
  return request.get('/sensitive/list', { params })
}
export function addSensitiveWord(data: {word:string, enable:boolean}) {
  return request.post('/sensitive/add', data)
}
export function updateSensitiveWord(id: number, data: {word:string, enable:boolean}) {
  return request.post(`/sensitive/update/${id}`, data)
}
export function delSensitiveWord(id: number) {
  return request.delete(`/sensitive/${id}`)
}
