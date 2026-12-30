import request from "@/utils/request";
export interface UserListReq {
  page: number;
  page_size: number;
  keyword?: string;
}
export function getUserList(params: UserListReq) {
  return request.get("/user/list", { params });
}
export function createUser(data: any) {
  return request.post("/user", data);
}
export function updateUser(id: number, data: any) {
  return request.put(`/user/${id}`, data);
}
export function deleteUser(id: number) {
  return request.delete(`/user/${id}`);
}

