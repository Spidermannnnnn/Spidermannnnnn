import request from "@/utils/request";

export function getWallet(tenantId: number, userId: number) {
  return request({
    url: "/wallet",
    method: "get",
    params: { tenant_id: tenantId, user_id: userId }
  })
}

export function adjustWallet(tenantId: number, userId: number, data: { amount: number; remark?: string }) {
  return request({
    url: "/wallet/adjust",
    method: "post",
    params: { tenant_id: tenantId, user_id: userId },
    data
  })
}

export function getWalletInfoApi() {
  return request({ url: "/wallet", method: "get" })
}

export function getBillListApi() {
  return request({ url: "/bill", method: "get" })
}

export function getWalletRecord(tenantId: number, userId: number, page: number, size: number) {
  return request({
    url: "/wallet_record",
    method: "get",
    params: { tenant_id: tenantId, user_id: userId, page, size }
  })
}

