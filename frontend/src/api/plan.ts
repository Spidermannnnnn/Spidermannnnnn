import request from "@/utils/request";

export function getPlanList() {
  return request({url:"/plan/plan/list", method:"get"})
}
export function createPlan(data: {name:string,max_render_count:number,max_duration:number,price:number}) {
  return request({url:"/plan/plan/create", method:"post", data})
}
export function createRecharge(data: {tenant_id:number,plan_id:number}) {
  return request({url:"/plan/recharge/create", method:"post", data})
}
export function paySuccess(orderId: number) {
  return request({url:`/plan/recharge/${orderId}/pay_success`, method:"post"})
}
export function redeemCode(data: {tenant_id:number,code:string}) {
  return request({url:"/plan/redeem/use", method:"post", data})
}

