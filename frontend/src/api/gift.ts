import request from '@/utils/request'
export function getGiftList(streamId: string, limit = 50) {
  return request.get('/gift/list', { params: { stream_id: streamId, limit } })
}
