import request from "@/utils/request";

export function getRechargeList(params) {
  return request({
    url: "/recharge",
    method: "get",
    params
  });
}

export function createRechargeOrder(data) {
  return request({
    url: "/recharge",
    method: "post",
    data
  });
}
