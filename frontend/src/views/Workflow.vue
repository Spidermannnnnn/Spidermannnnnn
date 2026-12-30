<template>
  <div class="workflow-page">
    <el-tabs v-model="tab" @tab-change="onTabChange">
      <el-tab-pane label="🧩 模板库" name="templates" />
      <el-tab-pane label="🚀 批量出片" name="batches" />
    </el-tabs>

    <!-- ================= 模板库 ================= -->
    <div v-if="tab === 'templates'">
      <div class="bar">
        <el-button type="primary" :icon="Plus" @click="openTplDialog">新建模板</el-button>
        <el-button @click="loadTemplates">刷新</el-button>
      </div>
      <el-table :data="templates" border size="small" v-loading="loadingTpl">
        <el-table-column prop="name" label="名称" min-width="160" />
        <el-table-column prop="category" label="分类" width="110" />
        <el-table-column label="镜头节点" width="90">
          <template #default="s">{{ (s.row.nodes || []).length }}</template>
        </el-table-column>
        <el-table-column label="跨剧目复用" width="110">
          <template #default="s">
            <el-tag v-if="s.row.cross_drama" size="small" type="warning" effect="plain">可复用</el-tag>
            <span v-else class="hint">仅本剧</span>
          </template>
        </el-table-column>
        <el-table-column prop="description" label="描述" min-width="180" show-overflow-tooltip />
        <el-table-column prop="updated_at" label="更新时间" width="170" />
        <el-table-column label="操作" width="230" fixed="right">
          <template #default="s">
            <el-button size="small" @click="previewTpl(s.row)">节点</el-button>
            <el-button size="small" type="primary" @click="instantiate(s.row)">实例化画布</el-button>
            <el-button size="small" type="danger" :disabled="s.row.is_system" @click="removeTpl(s.row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <!-- 新建模板 -->
      <el-dialog v-model="tplVisible" title="新建模板" width="520px">
        <el-form label-width="90px">
          <el-form-item label="名称" required>
            <el-input v-model="tplForm.name" placeholder="如：都市逆袭 6 镜开场模板" />
          </el-form-item>
          <el-form-item label="分类">
            <el-input v-model="tplForm.category" placeholder="剧情类型 / 场景" />
          </el-form-item>
          <el-form-item label="描述">
            <el-input v-model="tplForm.description" type="textarea" :rows="3" />
          </el-form-item>
          <el-form-item label="从画布另存">
            <el-select v-model="tplForm.from_canvas_id" clearable placeholder="选择已有画布（可选）" style="width:100%">
              <el-option v-for="c in canvases" :key="c.id" :value="c.id" :label="c.title || `画布 #${c.id}`" />
            </el-select>
          </el-form-item>
          <el-form-item label="跨剧目复用">
            <el-switch v-model="tplForm.cross_drama" active-text="允许复用到其他剧目" inactive-text="仅当前剧目" />
          </el-form-item>
        </el-form>
        <template #footer>
          <el-button @click="tplVisible = false">取消</el-button>
          <el-button type="primary" :loading="savingTpl" @click="saveTpl">保存</el-button>
        </template>
      </el-dialog>

      <!-- 节点预览 -->
      <el-dialog v-model="previewVisible" title="模板节点" width="620px">
        <el-table :data="previewNodes" border size="small">
          <el-table-column label="#" width="60">
            <template #default="s">{{ s.$index + 1 }}</template>
          </el-table-column>
          <el-table-column prop="title" label="镜头" min-width="140" />
          <el-table-column prop="prompt" label="提示词" min-width="220" show-overflow-tooltip />
          <el-table-column prop="dialogue" label="台词" min-width="160" show-overflow-tooltip />
        </el-table>

        <el-divider content-position="left">可复用素材（跨剧目）</el-divider>
        <el-table :data="previewAssets.available" border size="small" max-height="160">
          <el-table-column label="素材" min-width="160">
            <template #default="s">{{ s.row.name }}</template>
          </el-table-column>
          <el-table-column label="类型" width="100">
            <template #default="s">{{ s.row.kind }}</template>
          </el-table-column>
          <el-table-column label="归属剧目" width="120">
            <template #default="s">他剧 #{{ s.row.drama_id }}</template>
          </el-table-column>
        </el-table>

        <el-divider content-position="left">不可用素材（未开放跨剧目复用）</el-divider>
        <el-table :data="previewAssets.rejected" border size="small" max-height="160">
          <el-table-column label="素材" min-width="160">
            <template #default="s">{{ s.row.name || `#${s.row.asset_id}` }}</template>
          </el-table-column>
          <el-table-column label="类型" width="100">
            <template #default="s">{{ s.row.kind }}</template>
          </el-table-column>
          <el-table-column label="原因" min-width="220" show-overflow-tooltip>
            <template #default="s">{{ s.row.reason }}</template>
          </el-table-column>
        </el-table>
      </el-dialog>
    </div>

    <!-- ================= 批量出片 ================= -->
    <div v-if="tab === 'batches'">
      <div class="bar">
        <el-button type="primary" :icon="Plus" @click="openBatchDialog">新建批量任务</el-button>
        <el-button @click="loadBatches">刷新</el-button>
      </div>
      <el-table :data="batches" border size="small" v-loading="loadingBatch">
        <el-table-column prop="name" label="批次" min-width="160" />
        <el-table-column prop="drama_id" label="剧目" width="90" />
        <el-table-column label="状态" width="100">
          <template #default="s">
            <el-tag :type="statusTag(s.row.status)">{{ statusLabel(s.row.status) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="进度" width="120">
          <template #default="s">{{ s.row.done }}/{{ s.row.total }}（失败 {{ s.row.failed }}）</template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" width="170" />
        <el-table-column label="操作" width="180" fixed="right">
          <template #default="s">
            <el-button size="small" @click="viewBatch(s.row)">镜头清单</el-button>
            <el-button size="small" type="primary" :disabled="!(s.row.failed || s.row.status === 'partial')" @click="rerunBatch(s.row)">失败重跑</el-button>
          </template>
        </el-table-column>
      </el-table>

      <!-- 新建批量任务 -->
      <el-dialog v-model="batchVisible" title="批量出片" width="720px">
        <el-form label-width="100px">
          <el-form-item label="批次名称" required>
            <el-input v-model="batchForm.name" placeholder="如：第 1 集 6 镜批量" />
          </el-form-item>
          <el-form-item label="模板" required>
            <el-select v-model="batchForm.template_id" style="width:100%" @change="onPickTemplate" placeholder="选择模板">
              <el-option v-for="t in templates" :key="t.id" :value="t.id" :label="t.name" />
            </el-select>
          </el-form-item>
          <el-form-item label="剧目" required>
            <el-select v-model="batchForm.drama_id" style="width:100%" placeholder="选择剧目">
              <el-option v-for="d in dramas" :key="d.id" :value="d.id" :label="d.title || `剧目 #${d.id}`" />
            </el-select>
          </el-form-item>
          <el-form-item label="集数">
            <el-input-number v-model="batchForm.episode" :min="1" :max="999" />
          </el-form-item>
        </el-form>

        <el-divider content-position="left">素材替换（每行对应模板一个镜头槽位）</el-divider>
        <el-table :data="batchForm.replacements" border size="small">
          <el-table-column label="槽位" width="60">
            <template #default="s">{{ s.$index + 1 }}</template>
          </el-table-column>
          <el-table-column label="角色（多选）" min-width="240">
            <template #default="s">
              <el-select v-model="s.row.character_ids" multiple collapse-tags placeholder="选择角色" style="width:100%">
                <el-option v-for="c in characters" :key="c.id" :value="c.id" :label="c.name" />
              </el-select>
            </template>
          </el-table-column>
          <el-table-column label="场景" min-width="180">
            <template #default="s">
              <el-select v-model="s.row.scene_id" clearable placeholder="选择场景" style="width:100%">
                <el-option v-for="sc in scenes" :key="sc.id" :value="sc.id" :label="sc.name" />
              </el-select>
            </template>
          </el-table-column>
        </el-table>

        <template #footer>
          <el-button @click="batchVisible = false">取消</el-button>
          <el-button type="primary" :loading="submitting" @click="submitBatch">提交批量出片</el-button>
        </template>
      </el-dialog>

      <!-- 批次镜头清单 -->
      <el-dialog v-model="batchDetailVisible" title="批次镜头清单" width="680px">
        <el-table :data="batchDetailShots" border size="small">
          <el-table-column label="序号" width="70">
            <template #default="s">{{ s.row.seq }}</template>
          </el-table-column>
          <el-table-column prop="title" label="镜头" min-width="160" />
          <el-table-column label="角色" width="180">
            <template #default="s">{{ (s.row.character_ids || []).join(', ') }}</template>
          </el-table-column>
          <el-table-column label="被拒素材" min-width="180">
            <template #default="s">
              <el-tag v-for="r in (s.row.rejected_assets || [])" :key="r.asset_id" size="small" type="danger" effect="plain" style="margin:2px">
                {{ r.name || `#${r.asset_id}` }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="状态" width="110">
            <template #default="s"><el-tag :type="statusTag(s.row.status)">{{ statusLabel(s.row.status) }}</el-tag></template>
          </el-table-column>
        </el-table>
      </el-dialog>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import request from '@/utils/request'

const unwrap = (res: any) => (res && res.data !== undefined ? res.data : res)

const tab = ref<'templates' | 'batches'>('templates')

// ---------- 模板 ----------
const templates = ref<any[]>([])
const canvases = ref<any[]>([])
const loadingTpl = ref(false)
const tplVisible = ref(false)
const savingTpl = ref(false)
const tplForm = ref<any>({ name: '', description: '', category: '', from_canvas_id: null, cross_drama: true })
const previewVisible = ref(false)
const previewNodes = ref<any[]>([])
const previewAssets = ref<{ available: any[]; rejected: any[] }>({ available: [], rejected: [] })

// ---------- 批次 ----------
const batches = ref<any[]>([])
const dramas = ref<any[]>([])
const characters = ref<any[]>([])
const scenes = ref<any[]>([])
const loadingBatch = ref(false)
const batchVisible = ref(false)
const submitting = ref(false)
const batchForm = ref<any>({ template_id: null, drama_id: null, episode: 1, name: '', replacements: [] })
const batchDetailVisible = ref(false)
const batchDetailShots = ref<any[]>([])

const statusTag = (s: string) => ({ done: 'success', running: 'warning', partial: 'warning', failed: 'danger', pending: 'info' } as any)[s] || 'info'
const statusLabel = (s: string) => ({ done: '完成', running: '进行中', partial: '部分成功', failed: '失败', pending: '待处理' } as any)[s] || s

async function loadTemplates() {
  loadingTpl.value = true
  try {
    const res = unwrap(await request({ url: '/workflow/templates', method: 'get', params: { size: 100 } }))
    templates.value = res.list || []
  } finally { loadingTpl.value = false }
}

async function loadCanvases() {
  try {
    const res = unwrap(await request({ url: '/canvas', method: 'get', params: { page: 1, size: 50 } }))
    canvases.value = res.list || []
  } catch { canvases.value = [] }
}

function openTplDialog() {
  tplForm.value = { name: '', description: '', category: '', from_canvas_id: null, cross_drama: true }
  tplVisible.value = true
}

async function saveTpl() {
  if (!tplForm.value.name) { ElMessage.warning('请填写模板名称'); return }
  savingTpl.value = true
  try {
    await request({ url: '/workflow/templates', method: 'post', data: tplForm.value })
    ElMessage.success('模板已保存')
    tplVisible.value = false
    loadTemplates()
  } catch (e: any) { ElMessage.error(e?.response?.data?.detail || '保存失败') }
  finally { savingTpl.value = false }
}

async function previewTpl(row: any) {
  const res = unwrap(await request({ url: `/workflow/templates/${row.id}`, method: 'get' }))
  previewNodes.value = (res.nodes || []).map((n: any) => {
    const pkt = n.data || {}
    const cfg = pkt.config || {}
    return {
      title: pkt.label || n.title || '镜头',
      prompt: cfg.prompt || n.prompt || pkt.prompt || '',
      dialogue: cfg.dialogue || n.dialogue || pkt.dialogue || '',
    }
  })
  try {
    const ar = unwrap(await request({ url: `/workflow/templates/${row.id}/assets`, method: 'post', data: {} }))
    previewAssets.value = { available: ar.available || [], rejected: ar.rejected || [] }
  } catch {
    previewAssets.value = { available: [], rejected: [] }
  }
  previewVisible.value = true
}

async function removeTpl(row: any) {
  await request({ url: `/workflow/templates/${row.id}`, method: 'delete' })
  ElMessage.success('已删除')
  loadTemplates()
}

async function instantiate(row: any) {
  const title = `${row.name}（实例化）`
  await request({ url: `/workflow/templates/${row.id}/instantiate`, method: 'post', data: { title } })
  ElMessage.success('已实例化为新画布')
}

// ---------- 批次 ----------
async function loadBatches() {
  loadingBatch.value = true
  try {
    const res = unwrap(await request({ url: '/workflow/batches', method: 'get', params: { size: 100 } }))
    batches.value = res.list || []
  } finally { loadingBatch.value = false }
}

async function loadDramas() {
  const res = unwrap(await request({ url: '/drama/list', method: 'get' }))
  dramas.value = res.list || res || []
}

async function loadAssets() {
  try {
    const c = unwrap(await request({ url: '/production/assets', method: 'get', params: { kind: 'character', limit: 500 } }))
    characters.value = c.data || []
    const sc = unwrap(await request({ url: '/production/assets', method: 'get', params: { kind: 'scene', limit: 500 } }))
    scenes.value = sc.data || []
  } catch { /* 空兜底 */ }
}

function openBatchDialog() {
  batchForm.value = { template_id: null, drama_id: dramas.value[0]?.id ?? null, episode: 1, name: '', replacements: [] }
  batchVisible.value = true
}

async function onPickTemplate() {
  const tid = batchForm.value.template_id
  if (!tid) { batchForm.value.replacements = []; return }
  const res = unwrap(await request({ url: `/workflow/templates/${tid}`, method: 'get' }))
  const slots = (res.nodes || []).length
  batchForm.value.replacements = Array.from({ length: slots }, () => ({ character_ids: [], scene_id: null, voice_id: null }))
}

async function submitBatch() {
  if (!batchForm.value.template_id || !batchForm.value.drama_id) { ElMessage.warning('请选择模板和剧目'); return }
  if (!batchForm.value.name) { ElMessage.warning('请填写批次名称'); return }
  submitting.value = true
  try {
    const res = await request({ url: '/workflow/batches', method: 'post', data: batchForm.value })
    const r = unwrap(res)
    ElMessage.success(`批量任务已提交：完成 ${r.done}，失败 ${r.failed}`)
    batchVisible.value = false
    loadBatches()
  } catch (e: any) { ElMessage.error(e?.response?.data?.detail || '提交失败') }
  finally { submitting.value = false }
}

function viewBatch(row: any) {
  batchDetailShots.value = row.shots || []
  batchDetailVisible.value = true
}

async function rerunBatch(row: any) {
  await request({ url: `/workflow/batches/${row.id}/rerun`, method: 'post' })
  ElMessage.success('已重跑失败镜头')
  loadBatches()
}

function onTabChange() {
  if (tab.value === 'batches') loadBatches()
  else loadTemplates()
}

onMounted(() => {
  loadTemplates()
  loadCanvases()
  loadDramas()
  loadAssets()
})
</script>

<style scoped>
.bar { margin-bottom: 12px; display: flex; gap: 8px; }
</style>
