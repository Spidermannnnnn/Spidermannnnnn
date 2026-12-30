import request from '@/utils/request'
export function createStream(title: string) {
  return request.post('/stream/create', { params: { title } })
}
export function getStreamInfo(streamId: string) {
  return request.get(`/stream/${streamId}`)
}
export function getStreamUrls(streamId: string) {
  return request.get(`/stream/${streamId}/urls`)
}
export function startRecord(streamId: string) {
  return request.post(`/stream/${streamId}/record/start`)
}
export function stopRecord(streamId: string) {
  return request.post(`/stream/${streamId}/record/stop`)
}
