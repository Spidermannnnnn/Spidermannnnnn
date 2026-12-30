<template>
  <div class="openapi-page">
    <el-alert type="info" :closable="false" show-icon style="margin-bottom: 12px"
      title="开放平台：第三方系统 / Agent / 插件通过 API Key 接入"
      description="请求头携带 X-API-Key: <token> 或 Authorization: Bearer <token>。Key 明文仅创建时展示一次，请妥善保存。" />

    <div class="bar">
      <el-button type="primary" :icon="Plus" @click="openDialog">新建 API Key</el-button>
      <el-button @click="loadKeys">刷新</el-button>
    </div>

    <el-table :data="keys" border size="small" v-loading="loading">
      <el-table-column prop="name" label="名称" min-width="150" />
      <el-table-column prop="prefix" label="前缀" width="130">
        <template #default="s"><code>{{ s.row.prefix }}</code></template>
      </el-table-column>
      <el-table-column label="授权范围" min-width="160">
        <template #default="s">
          <el-tag v-for="sc in s.row.scopes || []" :key="sc" size="small" style="margin-right:4px">{{ sc }}</el-tag>
          <span v-if="!(s.row.scopes || []).length">—</span>
        </template>
      </el-table-column>
      <el-table-column label="状态" width="100">
        <template #default="s">
          <el-tag :type="s.row.status === 'active' ? 'success' : 'danger'">{{ s.row.status === 'active' ? '有效' : '已吊销' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="last_used_at" label="最后使用" width="170" />
      <el-table-column prop="created_at" label="创建时间" width="170" />
      <el-table-column label="操作" width="120" fixed="right">
        <template #default="s">
          <el-button size="small" type="danger" :disabled="s.row.status !== 'active'" @click="revoke(s.row)">吊销</el-button>
        </template>
      </el-table-column>
    </el-table>

    <!-- 新建 Key -->
    <el-dialog v-model="dialogVisible" title="新建 API Key" width="520px">
      <el-form label-width="90px">
        <el-form-item label="名称" required>
          <el-input v-model="form.name" placeholder="如：ERP 对接 / Agent 自动化" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="form.note" type="textarea" :rows="3" />
        </el-form-item>
        <el-form-item label="授权范围">
          <el-select v-model="form.scopes" multiple collapse-tags placeholder="留空表示全部放行" style="width:100%">
            <el-option label="模型读取 models:read" value="models:read" />
            <el-option label="镜头提交 shots:write" value="shots:write" />
            <el-option label="镜头读取 shots:read" value="shots:read" />
            <el-option label="剧目读取 dramas:read" value="dramas:read" />
            <el-option label="素材读取 assets:read" value="assets:read" />
            <el-option label="批次读取 batches:read" value="batches:read" />
            <el-option label="Agent 编排 agents:write" value="agents:write" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="submitting" @click="createKey">创建</el-button>
      </template>
    </el-dialog>

    <!-- 明文 Key 一次性展示 -->
    <el-dialog v-model="tokenVisible" title="API Key（仅展示一次）" width="560px">
      <el-alert type="warning" :closable="false" show-icon
        title="请立即复制保存；关闭后不再显示明文。" />
      <div class="token-box">
        <code>{{ plainToken }}</code>
      </div>
      <el-divider content-position="left">接入示例</el-divider>
      <pre class="curl">GET  /api/v1/open/meta/models
GET  /api/v1/open/dramas            # 剧目列表
GET  /api/v1/open/assets            # 素材列表
GET  /api/v1/open/shots?drama_id=1  # 镜头列表
GET  /api/v1/open/batches           # 批次列表
POST /api/v1/open/shots              # 提交镜头
POST /api/v1/open/agents/invoke      # 触发 Agent 编排
Authorization: Bearer {{ plainToken }}</pre>
      <template #footer>
        <el-button type="primary" @click="copyToken">复制 Key</el-button>
        <el-button @click="tokenVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import request from '@/utils/request'

const unwrap = (res: any) => (res && res.data !== undefined ? res.data : res)

const keys = ref<any[]>([])
const loading = ref(false)
const dialogVisible = ref(false)
const submitting = ref(false)
const form = ref<any>({ name: '', note: '', scopes: [] })
const tokenVisible = ref(false)
const plainToken = ref('')

async function loadKeys() {
  loading.value = true
  try {
    const res = unwrap(await request({ url: '/open/keys', method: 'get' }))
    keys.value = res.data || []
  } finally { loading.value = false }
}

function openDialog() {
  form.value = { name: '', note: '', scopes: [] }
  dialogVisible.value = true
}

async function createKey() {
  if (!form.value.name) { ElMessage.warning('请填写名称'); return }
  submitting.value = true
  try {
    const res = await request({ url: '/open/keys', method: 'post', data: form.value })
    const r = unwrap(res)
    plainToken.value = r.token
    dialogVisible.value = false
    tokenVisible.value = true
    loadKeys()
  } catch (e: any) { ElMessage.error(e?.response?.data?.detail || '创建失败') }
  finally { submitting.value = false }
}

async function revoke(row: any) {
  await request({ url: `/open/keys/${row.id}`, method: 'delete' })
  ElMessage.success('已吊销')
  loadKeys()
}

async function copyToken() {
  try {
    await navigator.clipboard.writeText(plainToken.value)
    ElMessage.success('已复制')
  } catch { ElMessage.warning('复制失败，请手动选择复制') }
}

onMounted(loadKeys)
</script>

<style scoped>
.bar { margin-bottom: 12px; display: flex; gap: 8px; }
.token-box { margin: 12px 0; padding: 12px; background: #f5f7fa; border-radius: 6px; }
.token-box code { font-size: 14px; word-break: break-all; }
.curl { background: #1e293b; color: #e2e8f0; padding: 12px; border-radius: 6px; font-size: 12px; }
</style>
