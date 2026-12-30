import request from '@/utils/request'
export function generateRedeemCode(data: any) {
  return request.post('/redeem/admin/generate', data)
}
export function useRedeemCode(code: string) {
  return request.post('/redeem/use', { code })
}
export function getRedeemCodeList() {
  return request.get('/redeem/admin/list')
}
