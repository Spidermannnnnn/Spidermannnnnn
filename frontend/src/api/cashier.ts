import request from "@/utils/request"

export interface RechargeOrderVO {
  order_no: string
  amount: number
  pay_tail?: number
  qrcode_url?: string
  status: string
}

// 创建个人收款订单（含尾数）—— 对齐 recharge_order.py 链路
export function createPersonalOrder(amount: number, channel: string) {
  return request.post("/recharge", { amount, pay_method: channel })
}

// 轮询订单状态
export function queryRechargeOrder(orderNo: string) {
  return request.get(`/recharge/${orderNo}/status`)
}

// 提交付款凭证
export function submitProof(orderNo: string, proofUrl: string, txnId = "") {
  return request.post(`/recharge/${orderNo}/proof`, {
    order_no: orderNo, proof_url: proofUrl, channel_txn_id: txnId,
  })
}

// 开发自测：模拟到账（生产删掉这个按钮）
export function devSim(orderNo: string, amount: number, channel: string) {
  return request.post(`/pay/notify/personal/dev-sim?order_no=${orderNo}&amount=${amount}&channel=${channel}`)
}
