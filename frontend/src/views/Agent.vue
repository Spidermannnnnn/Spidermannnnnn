<template>
  <div class="agent-page">
    <el-card shadow="never" class="panel">
      <div class="bar">
        <span class="title">🤖 Agent 一键编排</span>
        <el-button @click="loadRuns">刷新</el-button>
      </div>

      <el-form label-width="90px" inline>
        <el-form-item label="剧目" required>
          <el-select v-model="form.drama_id" placeholder="选择剧目" style="width: 200px">
            <el-option v-for="d in dramas" :key="d.id" :value="d.id" :label="d.title || `剧目 #${d.id}`" />
          </el-select>
        </el-form-item>
        <el-form-item label="已有剧本">
          <el-select v-model="form.script_id" clearable placeholder="可选，选中后填入内容" style="width: 220px" @change="onPickScript">
            <el-option v-for="s in scripts" :key="s.id" :value="s.id" :label="s.title || `剧本 #${s.id}`" />
          </el-select>
        </el-form-item>
        <el-form-item label="质量">
          <el-select v-model="form.quality" style="width: 120px">
            <el-option label="样片 draft" value="draft" />
            <el-option label="成片 final" value="final" />
          </el-select>
        </el-form-item>
        <el-form-item label="自动出片">
          <el-switch v-model="form.auto_enqueue" />
        </el-form-item>
      </el-form>

      <el-form label-width="90px">
        <el-form-item label="剧本内容">
          <el-input v-model="form.script_content" type="textarea" :rows="5"
            placeholder="粘贴剧本，或从上方已有剧本选择；先解析预览，确认微调后再落地镜头" />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" :loading="parsing" @click="parseDrafts">解析预览</el-button>
          <el-button :disabled="!drafts.length" @click="resetDrafts">清空草稿</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <!-- 草稿预览与微调 -->
    <el-card v-if="drafts.length" shadow="never" class="panel">
      <div class="bar">
        <span class="title">镜头草稿（{{ drafts.length }}），可微调标题 / 台词 / 提示词 / 绑定角色场景</span>
        <el-radio-group v-model="viewMode" size="small">
          <el-radio-button label="table">表格</el-radio-button>
          <el-radio-button label="grid">分镜预览</el-radio-button>
        </el-radio-group>
      </div>

      <el-table v-if="viewMode === 'table'" :data="drafts" border size="small">
        <el-table-column label="#" width="60">
          <template #default="s">{{ s.$index + 1 }}</template>
        </el-table-column>
        <el-table-column label="标题" min-width="150">
          <template #default="s"><el-input v-model="s.row.title" size="small" /></template>
        </el-table-column>
        <el-table-column label="台词" min-width="180">
          <template #default="s"><el-input v-model="s.row.dialogue" size="small" /></template>
        </el-table-column>
        <el-table-column label="提示词" min-width="220">
          <template #default="s"><el-input v-model="s.row.prompt" size="small" type="textarea" :rows="2" /></template>
        </el-table-column>
        <el-table-column label="角色" width="200">
          <template #default="s">
            <el-select v-model="s.row.character_ids" multiple size="small" style="width:100%" placeholder="选角色">
              <el-option v-for="c in characters" :key="c.id" :value="c.id" :label="c.name" />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="场景" width="170">
          <template #default="s">
            <el-select v-model="s.row.scene_id" clearable size="small" style="width:100%" placeholder="选场景">
              <el-option v-for="sc in scenes" :key="sc.id" :value="sc.id" :label="sc.name" />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="90" fixed="right">
          <template #default="s">
            <el-button size="small" type="danger" plain @click="drafts.splice(s.$index, 1)">移除</el-button>
          </template>
        </el-table-column>
      </el-table>

      <!-- 分镜预览板 -->
      <div v-else class="shot-grid">
        <div v-for="(d, i) in drafts" :key="i" class="shot-card">
          <div class="shot-thumb">
            <span class="shot-no">{{ i + 1 }}</span>
            <img v-if="firstRef(d)" :src="firstRef(d)" alt="" />
            <div v-else class="thumb-placeholder">分镜预览</div>
          </div>
          <div class="shot-body">
            <div class="shot-title">{{ d.title }}</div>
            <div class="shot-line" v-if="d.dialogue">「{{ d.dialogue }}」</div>
            <div class="shot-tags">
              <el-tag v-if="charName(d)" size="small">{{ charName(d) }}</el-tag>
              <el-tag v-if="sceneName(d)" size="small" type="info">{{ sceneName(d) }}</el-tag>
            </div>
            <div class="shot-meta">第 {{ d.episode || 1 }} 集 · 约 5s</div>
          </div>
        </div>
      </div>

      <div class="bar" style="margin-top: 12px">
        <el-button type="primary" :loading="submitting" @click="submitRun">确认落地并出片</el-button>
        <span class="hint">未开启自动出片时只落地镜头草稿，稍后可在列表补跑</span>
      </div>
    </el-card>

    <el-card shadow="never" class="panel">
      <div class="bar"><span class="title">编排任务</span></div>
      <el-table :data="runs" border size="small" v-loading="loading">
        <el-table-column prop="name" label="任务" min-width="180" />
        <el-table-column prop="drama_id" label="剧目" width="80" />
        <el-table-column label="状态" width="110">
          <template #default="s"><el-tag :type="statusTag(s.row.status)">{{ statusLabel(s.row.status) }}</el-tag></template>
        </el-table-column>
        <el-table-column label="进度" width="120">
          <template #default="s">{{ s.row.done }} / {{ s.row.total }}</template>
        </el-table-column>
        <el-table-column label="失败" width="80">
          <template #default="s">{{ s.row.failed }}</template>
        </el-table-column>
        <el-table-column prop="created_at" label="创建时间" width="170" />
        <el-table-column label="操作" width="240" fixed="right">
          <template #default="s">
            <el-button size="small" @click="viewRun(s.row)">镜头</el-button>
            <el-button size="small" type="primary" @click="enqueuePending(s.row)">补跑</el-button>
            <el-button size="small" type="danger" @click="rerunFailed(s.row)">重跑失败</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-dialog v-model="detailVisible" title="编排镜头清单" width="700px">
      <el-table :data="detailShots" border size="small">
        <el-table-column label="序号" width="70">
          <template #default="s">{{ s.row.seq }}</template>
        </el-table-column>
        <el-table-column prop="title" label="镜头" min-width="160" show-overflow-tooltip />
        <el-table-column label="角色" width="160">
          <template #default="s">{{ (s.row.character_ids || []).join(', ') }}</template>
        </el-table-column>
        <el-table-column label="场景" width="90">
          <template #default="s">{{ s.row.scene_id ?? '-' }}</template>
        </el-table-column>
        <el-table-column label="状态" width="110">
          <template #default="s"><el-tag :type="statusTag(s.row.status)">{{ statusLabel(s.row.status) }}</el-tag></template>
        </el-table-column>
      </el-table>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import request from '@/utils/request'

const unwrap = (res: any) => (res && res.data !== undefined ? res.data : res)

const runs = ref<any[]>([])
const dramas = ref<any[]>([])
const scripts = ref<any[]>([])
const characters = ref<any[]>([])
const scenes = ref<any[]>([])
const loading = ref(false)
const parsing = ref(false)
const submitting = ref(false)

const form = ref<any>({
  drama_id: null, script_id: null, script_content: '',
  quality: 'draft', auto_enqueue: true, aspect: '9:16',
})
const drafts = ref<any[]>([])
const viewMode = ref<'table' | 'grid'>('table')

const charName = (d: any) => { const id = (d.character_ids || [])[0]; const c = characters.value.find((x: any) => x.id === id); return c?.name || '' }
const sceneName = (d: any) => { const sc = scenes.value.find((x: any) => x.id === d.scene_id); return sc?.name || '' }
const firstRef = (d: any) => {
  const refs = d.ref_images || (d.views?.front ? [d.views.front] : [])
  return refs[0] || ''
}

const detailVisible = ref(false)
const detailShots = ref<any[]>([])

const statusTag = (s: string) => ({ done: 'success', running: 'warning', partial: 'warning', failed: 'danger', pending: 'info' } as any)[s] || 'info'
const statusLabel = (s: string) => ({ done: '完成', running: '进行中', partial: '部分成功', failed: '失败', pending: '待处理' } as any)[s] || s

async function loadRuns() {
  loading.value = true
  try {
    const res = unwrap(await request({ url: '/agent/runs', method: 'get', params: { size: 100 } }))
    runs.value = res.list || []
  } finally { loading.value = false }
}

async function loadDramas() {
  try {
    const res = unwrap(await request({ url: '/drama/list', method: 'get' }))
    dramas.value = res.list || res || []
  } catch { dramas.value = [] }
}

async function loadScripts() {
  try {
    const res = unwrap(await request({ url: '/script/list', method: 'get', params: { size: 100 } }))
    scripts.value = res.items || res.list || []
  } catch { scripts.value = [] }
}

async function loadAssets() {
  try {
    const c = unwrap(await request({ url: '/production/assets', method: 'get', params: { kind: 'character', limit: 500 } }))
    characters.value = c.data || []
    const sc = unwrap(await request({ url: '/production/assets', method: 'get', params: { kind: 'scene', limit: 500 } }))
    scenes.value = sc.data || []
  } catch { /* 空兜底 */ }
}

function onPickScript(id: number) {
  const s = scripts.value.find((x: any) => x.id === id)
  if (s) form.value.script_content = s.content || ''
}

function resetDrafts() { drafts.value = [] }

async function parseDrafts() {
  if (!form.value.drama_id) { ElMessage.warning('请选择剧目'); return }
  if (!form.value.script_content?.trim() && !form.value.script_id) { ElMessage.warning('请粘贴剧本或选择已有剧本'); return }
  parsing.value = true
  try {
    const res = unwrap(await request({ url: '/agent/runs/parse', method: 'post', data: form.value }))
    drafts.value = res.drafts || []
    ElMessage.success(`解析出 ${drafts.value.length} 个镜头草稿`)
  } catch (e: any) { ElMessage.error(e?.response?.data?.detail || '解析失败') }
  finally { parsing.value = false }
}

async function submitRun() {
  if (!drafts.value.length) { ElMessage.warning('请先解析预览镜头草稿'); return }
  submitting.value = true
  try {
    const payload = { ...form.value, drafts: drafts.value }
    const res = unwrap(await request({ url: '/agent/runs', method: 'post', data: payload }))
    ElMessage.success(`编排完成：镜头 ${res.total}，入队 ${res.done}，失败 ${res.failed}`)
    drafts.value = []
    loadRuns()
  } catch (e: any) { ElMessage.error(e?.response?.data?.detail || '编排失败') }
  finally { submitting.value = false }
}

async function viewRun(row: any) {
  const res = unwrap(await request({ url: `/agent/runs/${row.id}`, method: 'get' }))
  detailShots.value = res.shots || []
  detailVisible.value = true
}

async function enqueuePending(row: any) {
  await request({ url: `/agent/runs/${row.id}/enqueue`, method: 'post' })
  ElMessage.success('已补跑待入队镜头')
  loadRuns()
}

async function rerunFailed(row: any) {
  await request({ url: `/agent/runs/${row.id}/rerun`, method: 'post' })
  ElMessage.success('已重跑失败镜头')
  loadRuns()
}

onMounted(() => { loadRuns(); loadDramas(); loadScripts(); loadAssets() })
</script>

<style scoped>
.panel { margin-bottom: 12px; }
.bar { margin-bottom: 12px; display: flex; align-items: center; gap: 8px; }
.title { font-weight: 600; font-size: 15px; }
.hint { color: #909399; font-size: 12px; }
.shot-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 12px; }
.shot-card { border: 1px solid #ebeef5; border-radius: 8px; overflow: hidden; background: #fff; }
.shot-thumb { position: relative; aspect-ratio: 9 / 12; background: #f5f7fa; }
.shot-thumb img { width: 100%; height: 100%; object-fit: cover; }
.shot-no { position: absolute; top: 6px; left: 6px; z-index: 1; background: rgba(0,0,0,.55); color: #fff; border-radius: 4px; padding: 1px 7px; font-size: 12px; }
.thumb-placeholder { width: 100%; height: 100%; display: flex; align-items: center; justify-content: center; color: #b0b6c3; font-size: 13px; }
.shot-body { padding: 10px 12px; }
.shot-title { font-weight: 600; font-size: 13px; margin-bottom: 4px; }
.shot-line { color: #606266; font-size: 12px; margin-bottom: 6px; line-height: 1.5; }
.shot-tags { display: flex; gap: 4px; flex-wrap: wrap; margin-bottom: 6px; }
.shot-meta { color: #909399; font-size: 12px; }
</style>
