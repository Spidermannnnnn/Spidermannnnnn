import request from "./request";

// 兑换码后台管理，对齐后端 /api/v1/redeem/admin/*
export function getRedeemCodeListApi() {
  return request.get("/redeem/admin/list");
}

export function createRedeemCodeApi(data: any) {
  return request.post("/redeem/admin/generate", data);
}

export function deleteRedeemCodeApi(id: number) {
  return request.delete(`/redeem/admin/${id}`);
}
