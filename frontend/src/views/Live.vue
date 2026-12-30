<template>
  <div class="live-page">
    <!-- 顶部：直播间选择 / 新建 / 启停 -->
    <el-card class="top-bar">
      <div class="top-row">
        <el-select
          v-model="currentStreamId"
          placeholder="选择直播间"
          style="width: 240px"
          @change="onStreamChange"
        >
          <el-option
            v-for="s in liveList"
            :key="s.id"
            :label="`${s.name}（#${s.id}）`"
            :value="s.id"
          />
        </el-select>
        <el-button @click="openCreate">新建直播间</el-button>
        <el-button type="success" :disabled="!currentStreamId" @click="startLive">开播</el-button>
        <el-button type="danger" :disabled="!currentStreamId" @click="stopLive">停播</el-button>
        <el-tag v-if="currentStream" :type="currentStream.status === 'running' ? 'success' : 'info'">
          {{ currentStream.status === 'running' ? '直播中' : '未开播' }}
        </el-tag>
      </div>
    </el-card>

    <el-row :gutter="16">
      <!-- 左：弹幕播放器 + 发送条 -->
      <el-col :span="16">
        <el-card>
          <template #header>弹幕播放器（Canvas 多轨道）</template>
          <DanmakuPlayer
            ref="playerRef"
            :stream-id="currentStreamId"
            :height="340"
            @notice="onPlayerNotice"
          />

          <div class="send-bar">
            <el-color-picker v-model="sendColor" size="small" />
            <el-select v-model="sendEmoji" placeholder="表情" size="small" style="width: 100px">
              <el-option v-for="e in emojiOptions" :key="e" :label="e" :value="e" />
            </el-select>
            <el-input
              v-model="sendText"
              placeholder="发一条弹幕…"
              @keyup.enter="sendDanmaku"
              style="flex: 1"
            />
            <el-button type="primary" @click="sendDanmaku">发送</el-button>
          </div>

          <!-- 主播手动切镜头 -->
          <div class="manual-switch">
            <el-input
              v-model="targetNode"
              placeholder="目标节点ID（主播强制切镜头）"
              style="width: 260px"
            />
            <el-button type="warning" :disabled="!currentStreamId" @click="manualSwitch">
              强制切镜头
            </el-button>
          </div>
        </el-card>
      </el-col>

      <!-- 右：快捷短语 + 审计日志 -->
      <el-col :span="8">
        <el-card class="panel">
          <template #header>
            <div class="panel-header">
              <span>快捷短语</span>
              <el-button size="small" type="primary" @click="openPresetEdit()">新增</el-button>
            </div>
          </template>
          <div class="preset-list">
            <div v-for="p in presetList" :key="p.id" class="preset-item">
              <span class="preset-text" :style="{ color: p.color }">
                {{ p.emoji }} {{ p.content }}
              </span>
              <span class="preset-ops">
                <el-button link size="small" @click="sendPreset(p)">发送</el-button>
                <el-button link size="small" @click="openPresetEdit(p)">编辑</el-button>
                <el-button link size="small" type="danger" @click="removePreset(p.id)">删除</el-button>
              </span>
            </div>
            <el-empty v-if="!presetList.length" description="暂无快捷短语" :image-size="60" />
          </div>
        </el-card>

        <el-card class="panel">
          <template #header>
            <div class="panel-header">
              <span>操作审计</span>
              <el-button size="small" @click="loadAudit">刷新</el-button>
            </div>
          </template>
          <el-table :data="auditList" size="small" stripe max-height="320">
            <el-table-column prop="created_at" label="时间" width="150" />
            <el-table-column label="操作" width="110">
              <template #default="{ row }">
                <el-tag :type="actionTag(row.action)" size="small">
                  {{ actionLabel(row.action) }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="operator_name" label="操作人" width="90" />
            <el-table-column label="镜头" width="150">
              <template #default="{ row }">
                {{ row.source_node_id || '-' }} → {{ row.target_node_id || '-' }}
              </template>
            </el-table-column>
            <el-table-column prop="detail" label="说明" show-overflow-tooltip />
          </el-table>
          <el-pagination
            size="small"
            layout="prev, pager, next"
            :total="auditTotal"
            :page-size="auditPageSize"
            :current-page="auditPage"
            @current-change="loadAudit"
            style="margin-top: 8px; justify-content: flex-end"
          />
        </el-card>
      </el-col>
    </el-row>

    <!-- 新建直播间对话框 -->
    <el-dialog v-model="createVisible" title="新建直播间" width="420px">
      <el-form label-width="90px">
        <el-form-item label="名称">
          <el-input v-model="createForm.name" placeholder="直播间名称" />
        </el-form-item>
        <el-form-item label="画布ID">
          <el-input-number v-model="createForm.canvas_id" :min="1" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="createVisible = false">取消</el-button>
        <el-button type="primary" @click="submitCreate">创建</el-button>
      </template>
    </el-dialog>

    <!-- 快捷短语编辑对话框 -->
    <el-dialog v-model="presetVisible" :title="presetForm.id ? '编辑短语' : '新增短语'" width="420px">
      <el-form label-width="80px">
        <el-form-item label="内容">
          <el-input v-model="presetForm.content" />
        </el-form-item>
        <el-form-item label="颜色">
          <el-color-picker v-model="presetForm.color" />
        </el-form-item>
        <el-form-item label="表情">
          <el-select v-model="presetForm.emoji" style="width: 140px">
            <el-option v-for="e in emojiOptions" :key="e" :label="e" :value="e" />
          </el-select>
        </el-form-item>
        <el-form-item label="排序">
          <el-input-number v-model="presetForm.sort" :min="0" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="presetVisible = false">取消</el-button>
        <el-button type="primary" @click="submitPreset">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import DanmakuPlayer from "@/components/DanmakuPlayer.vue";
import {
  getLiveListApi,
  createLiveApi,
  startLiveApi,
  stopLiveApi,
  getPresetListApi,
  createPresetApi,
  updatePresetApi,
  deletePresetApi,
  getAuditListApi,
  manualSwitchNodeApi,
} from "@/api/live";

const emojiOptions = ["👍", "❤️", "😂", "🔥", "🎉", "👏", "💪", "✨"];

// 直播间
const liveList = ref<any[]>([]);
const currentStreamId = ref<number | null>(null);
const currentStream = computed(() => liveList.value.find((s) => s.id === currentStreamId.value));

const createVisible = ref(false);
const createForm = ref({ name: "", canvas_id: 1 });

// 弹幕发送
const playerRef = ref<any>(null);
const sendText = ref("");
const sendColor = ref("#ffffff");
const sendEmoji = ref("");

// 手动切镜头
const targetNode = ref("");

// 快捷短语
const presetList = ref<any[]>([]);
const presetVisible = ref(false);
const presetForm = ref<any>({ id: null, content: "", color: "#ffffff", emoji: "", sort: 0 });

// 审计
const auditList = ref<any[]>([]);
const auditTotal = ref(0);
const auditPage = ref(1);
const auditPageSize = 20;

const actionLabel = (a: string) =>
  ({ manual_switch: "手动切镜头", auto_branch: "弹幕分支", start: "开播", stop: "停播" }[a] || a);
const actionTag = (a: string) =>
  ({ manual_switch: "warning", auto_branch: "success", start: "primary", stop: "info" }[a] || "info");

async function loadLiveList() {
  const res = await getLiveListApi();
  liveList.value = res.items || [];
}

async function onStreamChange() {
  await loadAudit();
}

async function openCreate() {
  createForm.value = { name: "", canvas_id: 1 };
  createVisible.value = true;
}

async function submitCreate() {
  if (!createForm.value.name.trim()) return ElMessage.warning("请填写直播间名称");
  const obj = await createLiveApi(createForm.value.name, createForm.value.canvas_id);
  ElMessage.success("直播间已创建");
  createVisible.value = false;
  await loadLiveList();
  currentStreamId.value = obj.id;
}

async function startLive() {
  await startLiveApi(currentStreamId.value!);
  ElMessage.success("推流已启动");
  await loadLiveList();
}

async function stopLive() {
  await stopLiveApi(currentStreamId.value!);
  ElMessage.success("推流已停止");
  await loadLiveList();
}

function onPlayerNotice(payload: { type: string; msg: string }) {
  ElMessage.warning(payload.msg);
}

function sendDanmaku() {
  if (!sendText.value.trim() && !sendEmoji.value) return;
  playerRef.value?.sendDanmaku({
    text: sendText.value,
    color: sendColor.value,
    emoji: sendEmoji.value,
  });
  sendText.value = "";
}

function sendPreset(p: any) {
  playerRef.value?.sendDanmaku({ text: p.content, color: p.color, emoji: p.emoji });
}

async function manualSwitch() {
  if (!targetNode.value.trim()) return ElMessage.warning("请输入目标节点ID");
  await manualSwitchNodeApi({
    stream_id: currentStreamId.value!,
    target_node_id: targetNode.value.trim(),
  });
  ElMessage.success("已下发强制切换指令");
  targetNode.value = "";
  await loadAudit();
}

// ===== 快捷短语 CRUD =====
async function loadPreset() {
  const res = await getPresetListApi();
  presetList.value = res.items || [];
}

function openPresetEdit(p?: any) {
  presetForm.value = p
    ? { id: p.id, content: p.content, color: p.color, emoji: p.emoji, sort: p.sort }
    : { id: null, content: "", color: "#ffffff", emoji: "", sort: 0 };
  presetVisible.value = true;
}

async function submitPreset() {
  if (!presetForm.value.content.trim()) return ElMessage.warning("短语内容不能为空");
  if (presetForm.value.id) {
    await updatePresetApi(presetForm.value.id, presetForm.value);
    ElMessage.success("已更新");
  } else {
    await createPresetApi(presetForm.value);
    ElMessage.success("已新增");
  }
  presetVisible.value = false;
  await loadPreset();
}

async function removePreset(id: number) {
  await ElMessageBox.confirm("确认删除该快捷短语？", "提示", { type: "warning" });
  await deletePresetApi(id);
  ElMessage.success("已删除");
  await loadPreset();
}

// ===== 审计 =====
async function loadAudit() {
  if (!currentStreamId.value) return;
  const res = await getAuditListApi(currentStreamId.value, auditPage.value, auditPageSize);
  auditList.value = res.list || [];
  auditTotal.value = res.total || 0;
}

onMounted(async () => {
  await loadLiveList();
  await loadPreset();
});
</script>

<style scoped>
.live-page {
  padding: 16px;
}
.top-bar {
  margin-bottom: 16px;
}
.top-row {
  display: flex;
  align-items: center;
  gap: 12px;
}
.send-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 16px;
}
.manual-switch {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 12px;
}
.panel {
  margin-bottom: 16px;
}
.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.preset-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.preset-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 6px 10px;
  border: 1px solid #ebeef5;
  border-radius: 6px;
}
.preset-text {
  font-size: 14px;
}
.preset-ops {
  white-space: nowrap;
}
</style>

