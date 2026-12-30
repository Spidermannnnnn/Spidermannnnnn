import request from "@/utils/request";

const API_PREFIX = import.meta.env.VITE_API_BASE_URL || "/api/v1";

// ---------- 团队成员协同 ----------
export function listMembers(canvasId: number, params: { tenant_id: number; user_id: number }) {
  return request({ url: `/canvas/${canvasId}/members`, method: "get", params });
}

export function addMember(canvasId: number, data: { user_id: number; role: string }, params: { tenant_id: number; user_id: number }) {
  return request({ url: `/canvas/${canvasId}/members`, method: "post", data, params });
}

export function patchMember(canvasId: number, userId: number, data: { role: string }, params: { tenant_id: number; user_id: number }) {
  return request({ url: `/canvas/${canvasId}/members/${userId}`, method: "patch", data, params });
}

export function removeMember(canvasId: number, userId: number, params: { tenant_id: number; user_id: number }) {
  return request({ url: `/canvas/${canvasId}/members/${userId}`, method: "delete", params });
}


export function batchImportAsset(canvasId: number, assetIds: number[], params: { tenant_id: number; user_id: number }) {
  return request({ url: "/batch_import_asset", method: "post", data: { canvas_id: canvasId, asset_ids: assetIds }, params });
}

// 注意：EventSource 原生只支持 GET。此处用 fetch 的流式 POST 更稳妥，
// 但后端 canvas_batch.py 的 StreamingResponse 期望 POST + body + SSE，
// 故此处保持 fetch + ReadableStream 方式（不再用 EventSource）。
export async function batchGenScriptStream(
  canvasId: number,
  nodeIds: string[],
  prompt: string,
  params: { tenant_id: number; user_id: number }
): Promise<Response> {
  const qs = new URLSearchParams({
    tenant_id: String(params.tenant_id),
    user_id: String(params.user_id),
    canvas_id: String(canvasId),
  }).toString();
  const token = localStorage.getItem("token");
  return fetch(`${API_PREFIX}/batch_gen_script_stream?${qs}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ node_ids: nodeIds, prompt }),
  });
}

