import request from "@/utils/request";

export function getBillList(params) {
  return request({
    url: "/bill",
    method: "get",
    params
  });
}

export function createBill(data) {
  return request({
    url: "/bill",
    method: "post",
    data
  });
}
