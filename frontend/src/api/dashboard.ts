import request from '@/utils/request'
export function getOverview() {
  return request.get('/dashboard/overview')
}
export function getRenderDaily(days=7) {
  return request.get('/dashboard/chart/render_daily', {params:{days}})
}
export function getBillingDaily(days=7) {
  return request.get('/dashboard/chart/billing_daily', {params:{days}})
}
export function getAdminOverview() {
  return request.get('/dashboard/admin/overview')
}
