<script setup lang="ts">
import { ref, computed, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { VueFlow, useVueFlow } from '@vue-flow/core'
import { Background } from '@vue-flow/background'
import { Controls } from '@vue-flow/controls'
import { MiniMap } from '@vue-flow/minimap'
import { ElMessage, ElMessageBox, ElDialog } from 'element-plus'
import '@vue-flow/core/dist/style.css'
import '@vue-flow/background/dist/style.css'
import '@vue-flow/controls/dist/style.css'
import '@vue-flow/minimap/dist/style.css'
import type { DramaNode, DramaEdge, NodeCategory } from '@/types/canvas'
import NodePalette from '@/components/NodePalette.vue'
import NodeConfig from '@/components/NodeConfig.vue'
import DramaNode from '@/components/DramaNode.vue'
import { saveCanvasGraph, getCanvasDetail, exportCanvasTimeline, createSnapshot, createShare, submitRenderTask, restoreSnapshot, getSnapshotList } from '@/api/canvas'
import { listMembers, addMember, patchMember, removeMember } from '@/api/canvas'

const route = useRoute()
const { onNodeClick, onConnect, addEdges } = useVueFlow()

const selectedId = ref<string | null>(null)
const canvasId = ref<number | null>(null)
const canvasTitle = ref("未命名画布")
const tenantId = ref(1)
const userId = ref(1)
const readonly = ref(false)

const nodes = ref<DramaNode[]>([])
const edges = ref<DramaEdge[]>([])

const snapDialogOpen = ref(false)
const snapTitle = ref("")
const snapList = ref<any[]>([])
const shareDialogOpen = ref(false)
const sharePwd = ref("")
const shareReadonly = ref(true)
const shareExpireHour = ref<number>()
const shareLink = ref("")

const memberDialogOpen = ref(false)
const members = ref<any[]>([])
const inviteUserId = ref<number | null>(null)
const inviteRole = ref("viewer")

const selectedNode = computed(() =>
  nodes.value.find(n => n.id === selectedId.value) || null
)

onMounted(()=>{
  const qId = route.query.id as string
  if(qId) {
    canvasId.value = Number(qId)
    loadCanvas(canvasId.value)
  }
})

onNodeClick((event) => {
  selectedId.value = event.node.id
})

onConnect((params) => {
  addEdges([params])
})

function handleAddNode(category: NodeCategory) {
  if(readonly.value) return ElMessage.warning("只读模式不可编辑")
  const id = `n_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`
  const base = {
    id,
    type: 'drama-node' as const,
    position: { x: 200 + Math.random() * 200, y: 120 + Math.random() * 200 },
    data: {
      label: '',
      category,
      duration: 5,
      config: {} as Record<string, any>
    }
  }

  switch (category) {
    case 'material':
      base.data.label = '素材节点'
      base.data.config = { materialId: '', materialType: 'image', duration: 5 }
      break
    case 'avatar':
      base.data.label = '数字人节点'
      base.data.config = { avatarId: '', action: 'idle', script: '', duration: 5 }
      break
    case 'subtitle':
      base.data.label = '字幕节点'
      base.data.config = { text: '', fontSize: 24, color: '#ffffff', duration: 3 }
      break
    case 'transition':
      base.data.label = '转场节点'
      base.data.config = { transitionType: 'fade', transitionDuration: 0.5, duration: 1 }
      break
  }
  nodes.value.push(base)
}

function handleUpdateNode(node: DramaNode) {
  if(readonly.value) return
  const idx = nodes.value.findIndex(n => n.id === node.id)
  if (idx !== -1) {
    nodes.value[idx] = { ...node }
  }
}

function handleDeleteSelected() {
  if(readonly.value) return ElMessage.warning("只读模式不可编辑")
  if (!selectedId.value) return
  nodes.value = nodes.value.filter(n => n.id !== selectedId.value)
  edges.value = edges.value.filter(e => e.source !== selectedId.value && e.target !== selectedId.value)
  selectedId.value = null
}

async function handleSave() {
  if (!canvasId.value) {
    ElMessage.warning("请先新建画布！")
    return
  }
  await saveCanvasGraph(canvasId.value, {
    title: canvasTitle.value,
    nodes: nodes.value,
    edges: edges.value
  }, { tenant_id: tenantId.value, user_id: userId.value })
  ElMessage.success("画布保存成功")
}

async function handleExportTimeline() {
  if (!canvasId.value) {
    ElMessage.warning("请先保存画布")
    return
  }
  const res = await exportCanvasTimeline(canvasId.value, { tenant_id: tenantId.value, user_id: userId.value })
  const jsonStr = JSON.stringify(res.data, null, 2)
  const blob = new Blob([jsonStr], { type: "application/json" })
  const url = URL.createObjectURL(blob)
  const a = document.createElement("a")
  a.href = url
  a.download = `${canvasTitle.value}_timeline.json`
  a.click()
  URL.revokeObjectURL(url)
  ElMessage.success("时间线导出成功")
}

async function loadCanvas(id: number) {
  canvasId.value = id
  const res = await getCanvasDetail(id, { tenant_id: tenantId.value, user_id: userId.value })
  canvasTitle.value = res.data.title
  nodes.value = JSON.parse(res.data.nodes || "[]")
  edges.value = JSON.parse(res.data.edges || "[]")
  readonly.value = false
  ElMessage.success("画布加载完成")
}

async function handleCreateSnapshot() {
  if(!canvasId.value) return ElMessage.warning("先保存画布")
  await createSnapshot({ canvas_id: canvasId.value, title: snapTitle.value }, { tenant_id: tenantId.value, user_id: userId.value })
  ElMessage.success("快照已保存")
  snapDialogOpen.value = false
}

async function handleRefreshSnapList() {
  if(!canvasId.value) return
  const res = await getSnapshotList({ canvas_id: canvasId.value, tenant_id: tenantId.value, user_id: userId.value, page:1, size:20 })
  snapList.value = res.data.list
}

async function handleRestoreSnap(snap: any) {
  await ElMessageBox.confirm("确定恢复到此快照？当前画布会被覆盖")
  await restoreSnapshot(snap.id, { tenant_id: tenantId.value, user_id: userId.value })
  await loadCanvas(canvasId.value!)
  ElMessage.success("快照恢复完成")
}

async function handleCreateShare() {
  if(!canvasId.value) return ElMessage.warning("先保存画布")
  const res = await createShare({ canvas_id: canvasId.value, password: sharePwd.value || undefined, readonly: shareReadonly.value, expire_hours: shareExpireHour.value }, { tenant_id: tenantId.value, user_id: userId.value })
  shareLink.value = `${location.origin}/canvas-share?code=${res.data.share_code}`
  ElMessage.success("分享链接生成")
}

async function loadMembers() {
  if(!canvasId.value) return
  const res = await listMembers(canvasId.value, { tenant_id: tenantId.value, user_id: userId.value })
  members.value = res.data.members || []
}

async function handleInvite() {
  if(!canvasId.value) return ElMessage.warning("先保存画布")
  if(!inviteUserId.value) return ElMessage.warning("请填写成员用户 ID")
  await addMember(canvasId.value, { user_id: inviteUserId.value, role: inviteRole.value }, { tenant_id: tenantId.value, user_id: userId.value })
  inviteUserId.value = null
  ElMessage.success("成员已加入")
  await loadMembers()
}

async function handlePatchRole(row: any, role: string) {
  if(!canvasId.value) return
  await patchMember(canvasId.value, row.user_id, { role }, { tenant_id: tenantId.value, user_id: userId.value })
  ElMessage.success("角色已更新")
  await loadMembers()
}

async function handleRemove(row: any) {
  if(!canvasId.value) return
  await ElMessageBox.confirm(`确定移除成员 #${row.user_id}？`)
  await removeMember(canvasId.value, row.user_id, { tenant_id: tenantId.value, user_id: userId.value })
  ElMessage.success("成员已移除")
  await loadMembers()
}

const roleText = (r: string) => ({ owner: '负责人', editor: '编辑', viewer: '查看' } as any)[r] || r

async function handleSubmitRender() {
  if(!canvasId.value) return ElMessage.warning("先保存画布")
  await ElMessageBox.confirm("提交渲染任务，会自动校验节点参数")
  await submitRenderTask({ canvas_id: canvasId.value, title: canvasTitle.value }, { tenant_id: tenantId.value, user_id: userId.value })
  ElMessage.success("渲染任务提交成功！")
}
</script>

<template>
  <div class="canvas-editor">
    <div class="topbar">
      <div class="left">
        <span class="title">短剧画布编辑器 <el-tag v-if="readonly">只读</el-tag></span>
        <el-input v-model="canvasTitle" style="width:220px;margin-left:12px" :disabled="readonly"/>
      </div>
      <div class="btns">
        <el-button @click="handleSave" :disabled="readonly">💾 保存画布</el-button>
        <el-button @click="snapDialogOpen=true;handleRefreshSnapList()" :disabled="readonly">📸 快照</el-button>
        <el-button @click="shareDialogOpen=true">🔗 分享</el-button>
        <el-button @click="memberDialogOpen=true;loadMembers()">👥 成员</el-button>
        <el-button @click="handleExportTimeline">📤 导出时间线</el-button>
        <el-button type="primary" @click="handleSubmitRender">🎬 提交渲染</el-button>
        <el-button type="danger" @click="handleDeleteSelected" :disabled="readonly">删除选中节点</el-button>
      </div>
    </div>

    <div class="main">
      <NodePalette @add="handleAddNode" />

      <div class="flow-wrap">
        <VueFlow :nodes="nodes" :edges="edges">
          <Background />
          <Controls />
          <MiniMap />
        </VueFlow>
      </div>

      <NodeConfig :node="selectedNode" @update="handleUpdateNode" :readonly="readonly" />
    </div>

    <!-- 快照弹窗 -->
    <el-dialog v-model="snapDialogOpen" title="画布快照">
      <el-input v-model="snapTitle" placeholder="快照备注，如：版本1 开场修改"/>
      <el-button @click="handleCreateSnapshot">新建快照</el-button>
      <el-divider/>
      <el-table :data="snapList" border>
        <el-table-column prop="title" label="备注"/>
        <el-table-column prop="created_at" label="时间"/>
        <el-table-column label="操作">
          <template #default="scope">
            <el-button link @click="handleRestoreSnap(scope.row)">恢复</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-dialog>

    <!-- 分享弹窗 -->
    <el-dialog v-model="shareDialogOpen" title="分享画布">
      <el-form label-width="100px">
        <el-form-item label="访问密码">
          <el-input v-model="sharePwd" placeholder="留空无需密码"/>
        </el-form-item>
        <el-form-item label="只读">
          <el-switch v-model="shareReadonly"/>
        </el-form-item>
        <el-form-item label="过期小时">
          <el-input-number v-model="shareExpireHour" :min="1"/>
        </el-form-item>
      </el-form>
      <el-button @click="handleCreateShare">生成链接</el-button>
      <el-input v-model="shareLink" v-if="shareLink" readonly/>
    </el-dialog>

    <!-- 团队成员弹窗 -->
    <el-dialog v-model="memberDialogOpen" title="团队成员" width="560px">
      <el-row :gutter="8" class="invite-row">
        <el-col :span="10">
          <el-input-number v-model="inviteUserId" :min="1" controls-position="right" placeholder="成员用户 ID" style="width:100%" />
        </el-col>
        <el-col :span="8">
          <el-select v-model="inviteRole" style="width:100%">
            <el-option label="编辑" value="editor" />
            <el-option label="查看" value="viewer" />
          </el-select>
        </el-col>
        <el-col :span="6">
          <el-button type="primary" @click="handleInvite">邀请加入</el-button>
        </el-col>
      </el-row>
      <el-table :data="members" border class="member-table">
        <el-table-column prop="user_id" label="用户 ID" width="100" />
        <el-table-column label="角色">
          <template #default="scope">
            <el-select v-if="scope.row.role !== 'owner'" :model-value="scope.row.role" size="small"
                       @change="(v: string) => handlePatchRole(scope.row, v)">
              <el-option label="编辑" value="editor" />
              <el-option label="查看" value="viewer" />
            </el-select>
            <el-tag v-else type="success" effect="plain">负责人</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="100">
          <template #default="scope">
            <el-button v-if="scope.row.role !== 'owner'" link type="danger" @click="handleRemove(scope.row)">移除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-dialog>
  </div>
</template>

<style scoped>
.canvas-editor {
  height: calc(100vh - 60px);
  display: flex;
  flex-direction: column;
  background: #f5f7fa;
}
.topbar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 12px 20px;
  background: #fff;
  border-bottom: 1px solid #e4e7ed;
}
.left {
  display: flex;
  align-items: center;
}
.title {
  font-weight: bold;
  font-size: 16px;
}
.btns {
  display: flex;
  gap: 8px;
}
.main {
  flex: 1;
  display: flex;
  gap: 12px;
  padding: 12px;
  overflow: hidden;
}
.flow-wrap {
  flex: 1;
  background: #fff;
  border-radius: 8px;
  border: 1px solid #e4e7ed;
  overflow: hidden;
}
</style>

