import request from "./request";

// ===== 直播间管理 =====
export function getLiveAssetListApi() {
  return request.get("/live/asset-list");
}

export function getLiveListApi(page = 1, size = 20) {
  return request.get("/live/list", { params: { page, size } });
}

export function createLiveApi(name: string, canvas_id: number | null) {
  return request.post("/live/create", { name, canvas_id });
}

export function startLiveApi(stream_id: number) {
  return request.post(`/live/${stream_id}/start`);
}

export function stopLiveApi(stream_id: number) {
  return request.post(`/live/${stream_id}/stop`);
}

// ===== 弹幕快捷短语 =====
export function getPresetListApi() {
  return request.get("/danmaku/preset/list");
}

export function createPresetApi(data: { content: string; color?: string; emoji?: string; sort?: number }) {
  return request.post("/danmaku/preset", data);
}

export function updatePresetApi(id: number, data: { content: string; color?: string; emoji?: string; sort?: number }) {
  return request.put(`/danmaku/preset/${id}`, data);
}

export function deletePresetApi(id: number) {
  return request.delete(`/danmaku/preset/${id}`);
}

// ===== 直播操作审计 =====
export function getAuditListApi(stream_id: number, page = 1, page_size = 20) {
  return request.get("/live/control/audit/list", {
    params: { stream_id, page, page_size },
  });
}

// ===== 主播手动切镜头 =====
export function manualSwitchNodeApi(data: {
  stream_id: number;
  target_node_id: string;
  source_node_id?: string | null;
}) {
  return request.post("/live/control/switch-node", null, { params: data });
}

// ===== 兼容旧页面 LiveCenter.vue 的别名 =====
export const getLiveList = getLiveListApi;
export const createLive = createLiveApi;
export const stopLive = stopLiveApi;

