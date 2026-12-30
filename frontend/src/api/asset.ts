import request from "./request";

export function getAssetListApi() {
  return request.get("/asset/list");
}

export function uploadAssetApi(data: FormData) {
  return request.post("/asset/upload", data);
}

export function deleteAssetApi(id: string) {
  return request.delete(`/asset/${id}`);
}

