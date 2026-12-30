import request from "@/utils/request";

export function getRenderList(params: {
  tenant_id: number;
  user_id: number;
  page: number;
  size: number;
  status?: string;
}) {
  return request({ url: "/render", method: "get", params });
}

export function getRenderDetail(taskId: number, params: { tenant_id: number; user_id: number }) {
  return request({ url: `/render/${taskId}`, method: "get", params });
}

export function cancelRenderTask(taskId: number, params: { tenant_id: number; user_id: number }) {
  return request({ url: `/render/${taskId}/cancel`, method: "put", params });
}

export function delRenderTask(taskId: number, params: { tenant_id: number; user_id: number }) {
  return request({ url: `/render/${taskId}`, method: "delete", params });
}

