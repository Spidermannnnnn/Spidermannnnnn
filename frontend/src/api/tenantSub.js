import request from "@/utils/request";

export function getTenantSubList(params) {
  return request({
    url: "/tenant-sub",
    method: "get",
    params
  });
}

export function createTenantSub(data) {
  return request({
    url: "/tenant-sub",
    method: "post",
    data
  });
}
