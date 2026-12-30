<template>
  <div class="branch-editor">
    <div class="be-header">
      <div class="be-title">互动剧本分支编辑器</div>
      <div class="be-tools">
        <el-select
          v-model="canvasId"
          placeholder="选择画布"
          style="width: 260px"
          @change="loadCanvas"
        >
          <el-option
            v-for="c in canvasList"
            :key="c.id"
            :label="c.title"
            :value="c.id"
          />
        </el-select>
        <el-button @click="loadCanvas" :disabled="!canvasId">刷新</el-button>
        <el-button type="primary" @click="openAddRule">手动新建规则</el-button>
      </div>
    </div>

    <el-row :gutter="16" class="be-body">
      <el-col :span="18">
        <div class="flow-wrap">
          <VueFlow
            v-model:nodes="nodes"
            v-model:edges="edges"
            :nodes-draggable="false"
            :connectable="true"
            fit-view-on-init
            @connect="onConnect"
            @edge-click="onEdgeClick"
          >
            <template #node="node">
              <div class="be-node" :class="node.data.category">
                <div class="be-node-label">{{ node.data.label || "未命名镜头" }}</div>
                <div v-if="node.data.config?.script" class="be-node-sub">
                  {{ node.data.config.script }}
                </div>
              </div>
            </template>
          </VueFlow>
          <div class="flow-legend">
            <span class="legend-line normal"></span> 正常剧情线
            <span class="legend-line branch"></span> 弹幕触发分支
          </div>
        </div>
      </el-col>

      <el-col :span="6">
        <el-card shadow="never" class="rule-panel">
          <template #header>
            <span>分支规则（{{ rules.length }}）</span>
          </template>
          <el-empty v-if="!rules.length" description="暂无规则，从镜头拖出连线配置" />
          <div v-for="r in rules" :key="r.id" class="rule-item">
            <div class="rule-head">
              <span class="rule-label">{{ r.label || "未命名分支" }}</span>
              <el-button
                link
                type="danger"
                size="small"
                @click="removeRule(r)"
              >删除</el-button>
            </div>
            <div class="rule-flow">
              {{ nodeLabel(r.source_node_id) }} → {{ nodeLabel(r.target_node_id) }}
            </div>
            <div class="rule-keywords">
              <el-tag
                v-for="k in r.keywords"
                :key="k"
                size="small"
                type="warning"
                class="kw-tag"
              >{{ k }}</el-tag>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 规则配置弹窗 -->
    <el-dialog v-model="ruleDialog" :title="editingRule ? '编辑分支规则' : '新建分支规则'" width="520px">
      <el-form :model="ruleForm" label-width="100px">
        <el-form-item label="分支名称">
          <el-input v-model="ruleForm.label" placeholder="如：复仇线 / 原谅线" />
        </el-form-item>
        <el-form-item label="源镜头">
          <el-select v-model="ruleForm.source_node_id" placeholder="不选则全局触发" clearable>
            <el-option
              v-for="n in nodes"
              :key="n.id"
              :label="n.data?.label || n.id"
              :value="String(n.id)"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="目标镜头">
          <el-select v-model="ruleForm.target_node_id" placeholder="弹幕命中后跳转到">
            <el-option
              v-for="n in nodes"
              :key="n.id"
              :label="n.data?.label || n.id"
              :value="String(n.id)"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="触发关键词">
          <div class="kw-editor">
            <el-tag
              v-for="(k, i) in ruleForm.keywords"
              :key="i"
              closable
              @close="ruleForm.keywords.splice(i, 1)"
              class="kw-tag"
            >{{ k }}</el-tag>
            <el-input
              v-model="kwInput"
              size="small"
              placeholder="输入后回车添加"
              style="width: 160px"
              @keyup.enter="addKeyword"
            />
          </div>
        </el-form-item>
        <el-form-item label="优先级">
          <el-input-number v-model="ruleForm.weight" :min="1" :max="99" />
          <span class="tip">数值越小越优先命中</span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="ruleDialog = false">取消</el-button>
        <el-button type="primary" @click="submitRule">保存规则</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed } from "vue";
import { VueFlow } from "@vue-flow/core";
import "@vue-flow/core/dist/style.css";
import "@vue-flow/core/dist/theme-default.css";
import { ElMessage, ElMessageBox } from "element-plus";
import {
  getBranchCanvasList,
  getBranchRules,
  createBranchRule,
  updateBranchRule,
  deleteBranchRule,
  type BranchRule,
} from "@/api/branch";

interface FlowNode {
  id: string;
  position: { x: number; y: number };
  data: any;
  [key: string]: any;
}
interface FlowEdge {
  id: string;
  source: string;
  target: string;
  label?: string;
  type?: string;
  style?: any;
  data?: any;
  [key: string]: any;
}

const canvasList = ref<any[]>([]);
const canvasId = ref<number | null>(null);
const nodes = ref<FlowNode[]>([]);
const baseEdges = ref<FlowEdge[]>([]); // 原有正常剧情线
const rules = ref<BranchRule[]>([]);

const ruleDialog = ref(false);
const editingRule = ref<BranchRule | null>(null);
const kwInput = ref("");
const ruleForm = ref({
  source_node_id: null as string | null,
  target_node_id: "",
  keywords: [] as string[],
  label: "",
  weight: 1,
});

// 分支规则边：由 rules 派生
const edges = computed<FlowEdge[]>(() => {
  const normal: FlowEdge[] = baseEdges.value.map((e) => ({
    ...e,
    type: "default",
    style: { stroke: "#94a3b8", strokeWidth: 1.5 },
    label: e.label,
  }));
  const branch: FlowEdge[] = rules.value.map((r) => ({
    id: `branch-${r.id}`,
    source: r.source_node_id || r.target_node_id,
    target: r.target_node_id,
    type: "default",
    label: r.label || r.keywords.join("、"),
    style: { stroke: "#f59e0b", strokeWidth: 2, strokeDasharray: "6 4" },
    data: { rule_id: r.id, isBranch: true, keywords: r.keywords },
  }));
  return [...normal, ...branch];
});

function nodeLabel(id?: string | null) {
  if (!id) return "全局";
  const n = nodes.value.find((x) => String(x.id) === String(id));
  return n?.data?.label || id;
}

async function initCanvasList() {
  const res = await getBranchCanvasList();
  canvasList.value = res.items || [];
}

async function loadCanvas() {
  if (!canvasId.value) return;
  const res = await getBranchRules(canvasId.value);
  nodes.value = (res.nodes || []).map((n: any) => ({ ...n, id: String(n.id) }));
  baseEdges.value = (res.edges || []).map((e: any) => ({ ...e, id: String(e.id) }));
  rules.value = res.rules || [];
}

// 画布上拖出一条连线
function onConnect(conn: { source: string; target: string }) {
  if (!conn.source || !conn.target) return;
  if (conn.source === conn.target) {
    ElMessage.warning("不能连接到自身节点");
    return;
  }
  editingRule.value = null;
  ruleForm.value = {
    source_node_id: conn.source,
    target_node_id: conn.target,
    keywords: [],
    label: "",
    weight: 1,
  };
  kwInput.value = "";
  ruleDialog.value = true;
}

function openAddRule() {
  editingRule.value = null;
  ruleForm.value = {
    source_node_id: null,
    target_node_id: "",
    keywords: [],
    label: "",
    weight: 1,
  };
  kwInput.value = "";
  ruleDialog.value = true;
}

function addKeyword() {
  const v = kwInput.value.trim();
  if (v && !ruleForm.value.keywords.includes(v)) {
    ruleForm.value.keywords.push(v);
  }
  kwInput.value = "";
}

async function submitRule() {
  if (!ruleForm.value.target_node_id) {
    ElMessage.warning("请选择跳转目标镜头");
    return;
  }
  if (!ruleForm.value.keywords.length) {
    ElMessage.warning("至少添加一个触发关键词");
    return;
  }
  const payload = {
    canvas_id: canvasId.value!,
    source_node_id: ruleForm.value.source_node_id,
    target_node_id: ruleForm.value.target_node_id,
    keywords: ruleForm.value.keywords,
    label: ruleForm.value.label || null,
    weight: ruleForm.value.weight,
  };
  if (editingRule.value) {
    await updateBranchRule(editingRule.value.id, payload);
    ElMessage.success("规则已更新");
  } else {
    await createBranchRule(payload);
    ElMessage.success("分支规则已保存");
  }
  ruleDialog.value = false;
  loadCanvas();
}

async function removeRule(r: BranchRule) {
  await ElMessageBox.confirm(`确定删除分支「${r.label || r.keywords.join("、")}」？`);
  await deleteBranchRule(r.id);
  ElMessage.success("规则已删除");
  loadCanvas();
}

// 点击分支边，可编辑
function onEdgeClick(edge: any) {
  if (!edge.data?.isBranch) return;
  const rule = rules.value.find((r) => r.id === edge.data.rule_id);
  if (!rule) return;
  editingRule.value = rule;
  ruleForm.value = {
    source_node_id: rule.source_node_id,
    target_node_id: rule.target_node_id,
    keywords: [...rule.keywords],
    label: rule.label || "",
    weight: rule.weight,
  };
  kwInput.value = "";
  ruleDialog.value = true;
}

initCanvasList();
</script>

<style scoped>
.branch-editor {
  height: 100%;
  display: flex;
  flex-direction: column;
  padding: 16px;
  box-sizing: border-box;
}
.be-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}
.be-title {
  font-size: 16px;
  font-weight: 600;
}
.be-tools {
  display: flex;
  gap: 10px;
  align-items: center;
}
.be-body {
  flex: 1;
}
.flow-wrap {
  position: relative;
  height: 72vh;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  overflow: hidden;
}
.flow-legend {
  position: absolute;
  left: 12px;
  bottom: 12px;
  background: rgba(255, 255, 255, 0.9);
  padding: 6px 10px;
  border-radius: 6px;
  font-size: 12px;
  color: #555;
  display: flex;
  gap: 14px;
  align-items: center;
}
.legend-line {
  display: inline-block;
  width: 22px;
  height: 0;
  border-top: 2px solid #94a3b8;
  margin-right: 4px;
}
.legend-line.branch {
  border-top: 2px dashed #f59e0b;
}
.be-node {
  padding: 8px 12px;
  border-radius: 8px;
  background: #fff;
  border: 1px solid #cbd5e1;
  min-width: 160px;
  max-width: 240px;
  font-size: 13px;
}
.be-node.avatar {
  border-color: #1890ff;
  background: #e6f7ff;
}
.be-node.subtitle {
  border-color: #52c41a;
  background: #f0fff4;
}
.be-node.transition {
  border-color: #fa8c16;
  background: #fff7e6;
}
.be-node-label {
  font-weight: 600;
}
.be-node-sub {
  margin-top: 4px;
  font-size: 11px;
  color: #666;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.rule-panel {
  height: 72vh;
  overflow-y: auto;
}
.rule-item {
  padding: 10px 0;
  border-bottom: 1px dashed #eee;
}
.rule-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.rule-label {
  font-weight: 600;
  font-size: 13px;
}
.rule-flow {
  font-size: 12px;
  color: #666;
  margin: 4px 0;
}
.kw-tag {
  margin: 2px 4px 2px 0;
}
.kw-editor {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
}
.tip {
  margin-left: 10px;
  font-size: 12px;
  color: #999;
}
</style>
