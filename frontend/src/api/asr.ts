import request from "./request";
export function getAsrListApi() {
  return request.get("/asr/list");
}
export function createAsrApi(data: FormData) {
  return request.post("/asr/create", data);
}
export function deleteAsrApi(id: string) {
  return request.delete(`/asr/${id}`);
}

