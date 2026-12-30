import request from '@/utils/request'
export function getPlanList() {
  return request.get('/subscription/plan/list')
}
export function buyPlan(planId: number, cycle: 'month' | 'year') {
  return request.post('/subscription/buy', { plan_id: planId, cycle })
}
export function getMySub() {
  return request.get('/subscription/my')
}
export function getBillingLog() {
  return request.get('/subscription/billing/log')

export function getCloudPrice() {
  return request.get('/subscription/cloud-price')
}
export function buyCloudSeconds(seconds: number) {
  return request.post('/subscription/cloud-seconds/buy', { seconds })
}
