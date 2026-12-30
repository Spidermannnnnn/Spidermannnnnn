import request from "./request";
export function getScriptListApi() {
  return request.get("/script/list");
}
export function saveScriptApi(data: any) {
  return request.post("/script/save", data);
}
export function deleteScriptApi(id: string) {
  return request.delete(`/script/${id}`);
}

