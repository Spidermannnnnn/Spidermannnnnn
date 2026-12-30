import request from '@/utils/request'
export function getDanmakuHistory(streamId: string, limit = 50) {
  return request.get('/danmaku/history', { params: { stream_id: streamId, limit } })
}
export function delDanmaku(id: number) {
  return request.delete(`/danmaku/${id}`)
}
export function clearStreamDanmaku(streamId: string) {
  return request.delete('/danmaku/batch', { params: { stream_id: streamId } })
}
