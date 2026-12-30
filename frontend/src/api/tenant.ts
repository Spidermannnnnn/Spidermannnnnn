import request from "./request";

export function getTenantListApi() {
  return request.get("/tenant/list");
}

export function saveTenantApi(data: {
  id?: number | null;
  name: string;
  contact_email?: string | null;
  is_active?: boolean;
}) {
  return request.post("/tenant/save", data);
}

export function deleteTenantApi(id: number) {
  return request.delete(`/tenant/${id}`);
}
