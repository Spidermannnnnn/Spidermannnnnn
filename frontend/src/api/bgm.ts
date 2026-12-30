import request from "./request";
export function getBgmListApi(){
  return request.get("/bgm/list");
}
export function uploadBgmApi(data:FormData){
  return request.post("/bgm/upload", data);
}
export function deleteBgmApi(id:string){
  return request.delete(`/bgm/${id}`);
}

