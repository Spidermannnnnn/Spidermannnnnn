import request from "./request";
export function getRenderTaskListApi() {
  return request.get("/render_task/list");
}
export function deleteRenderTaskApi(id: string) {
  return request.delete(`/render_task/${id}`);
}

