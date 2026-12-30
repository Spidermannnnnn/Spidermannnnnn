import request from "@/utils/request";

export interface BranchRule {
  id: number;
  canvas_id: number;
  source_node_id: string | null;
  target_node_id: string;
  keywords: string[];
  label: string | null;
  weight: number;
}

export interface RulePayload {
  canvas_id: number;
  source_node_id?: string | null;
  target_node_id: string;
  keywords: string[];
  label?: string | null;
  weight?: number;
}

// 可配置分支的画布列表
export function getBranchCanvasList() {
  return request({ url: "/branch/canvas_list", method: "get" });
}

// 画布节点 + 分支规则
export function getBranchRules(canvasId: number) {
  return request({ url: "/branch/rules", method: "get", params: { canvas_id: canvasId } });
}

// 新建规则
export function createBranchRule(data: RulePayload) {
  return request({ url: "/branch/rules", method: "post", data });
}

// 更新规则
export function updateBranchRule(id: number, data: RulePayload) {
  return request({ url: `/branch/rules/${id}`, method: "put", data });
}

// 删除规则
export function deleteBranchRule(id: number) {
  return request({ url: `/branch/rules/${id}`, method: "delete" });
}
