import request from "./request";
export function getAvatarListApi(){
  return request.get("/avatar/list");
}
export function uploadAvatarApi(data:FormData){
  return request.post("/avatar/upload", data);
}
export function deleteAvatarApi(id:string){
  return request.delete(`/avatar/${id}`);
}

