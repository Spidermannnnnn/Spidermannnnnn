<template>
  <div class="webhook-page">
    <el-card shadow="never" class="panel">
      <div class="bar">
        <span class="title">🪝 Webhook 事件回调</span>
        <el-button type="primary" :icon="Plus" @click="openDialog">新建订阅</el-button>
        <el-button @click="loadSubs">刷新</el-button>
      </div>
      <el-alert type="info" :closable="false" show-icon style="margin-bottom:12px"
        title="出片成功/失败、批次与编排完成时，会向订阅 URL 投递事件；请求头 X-Webhook-Signature 为 HMAC-SHA256(secret, body)，第三方用同一 secret 验签。" />
      <el-table :data="subs" border size="small" v-loading="loading">
        <el-table-column prop="name" label="名称" min-width="140" />
        <el-table-column prop="url" label="回调 URL" min-width="220" show-overflow-tooltip />
        <el-table-column label="订阅事件" min-width="200">
          <template #default="s">
            <el-tag v-for="e in s.row.events || allEvents" :key="e" size="small" style="margin:2px">{{ e }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="s"><el-tag :type="s.row.status === 'active' ? 'success' : 'info'">{{ s.row.status === 'active' ? '启用' : '停用' }}</el-tag></template>
        </el-table-column>
        <el-table-column prop="fail_count" label="失败" width="80" />
        <el-table-column prop="last_triggered_at" label="最近触发" width="170" />
        <el-table-column label="操作" width="260" fixed="right">
          <template #default="s">
            <el-button size="small" @click="viewDeliveries(s.row)">投递</el-button>
            <el-button size="small" type="warning" @click="rotateSecret(s.row)">轮换密钥</el-button>
            <el-button size="small" type="danger" @click="removeSub(s.row)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 新建 / 编辑订阅 -->
    <el-dialog v-model="visible" :title="form.id ? '编辑订阅' : '新建订阅'" width="560px">
      <el-form label-width="90px">
        <el-form-item label="名称" required>
          <el-input v-model="form.name" placeholder="如：内部制片系统回调" />
        </el-form-item>
        <el-form-item label="回调 URL" required>
          <el-input v-model="form.url" placeholder="https://example.com/hook" />
        </el-form-item>
        <el-form-item label="订阅事件">
          <el-select v-model="form.events" multiple style="width:100%" placeholder="不选即订阅全部事件">
            <el-option v-for="e in allEvents" :key="e" :value="e" :label="e" />
          </el-select>
        </el-form-item>
        <el-form-item label="附加头">
          <el-input v-model="headersText" type="textarea" :rows="3" placeholder='{"Authorization": "Bearer ..."}' />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="visible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="saveSub">保存</el-button>
      </template>
    </el-dialog>

    <!-- 完整密钥展示 -->
    <el-dialog v-model="secretVisible" title="Webhook 签名密钥" width="520px">
      <el-alert type="warning" :closable="false" show-icon title="请立即保存到你的回调服务，关闭后不再完整展示。" />
      <el-input :model-value="secretValue" readonly style="margin-top:12px" />
      <template #footer><el-button type="primary" @click="secretVisible = false">我已保存</el-button></template>
    </el-dialog>

    <!-- 投递记录 -->
    <el-dialog v-model="delVisible" title="投递记录" width="720px">
      <el-table :data="deliveries" border size="small">
        <el-table-column prop="event_type" label="事件" width="130" />
        <el-table-column label="状态" width="100">
          <template #default="s"><el-tag :type="delTag(s.row.status)">{{ delLabel(s.row.status) }}</el-tag></template>
        </el-table-column>
        <el-table-column prop="attempts" label="次数" width="70" />
        <el-table-column prop="response_code" label="响应码" width="90" />
        <el-table-column prop="error" label="错误" min-width="160" show-overflow-tooltip />
        <el-table-column prop="created_at" label="时间" width="170" />
      </el-table>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus } from '@element-plus/icons-vue'
import request from '@/utils/request'

const unwrap = (res: any) => (res && res.data !== undefined ? res.data : res)

const allEvents = ['shot.ready', 'shot.failed', 'batch.done', 'agent.done']

const subs = ref<any[]>([])
const loading = ref(false)
const visible = ref(false)
const saving = ref(false)
const form = ref<any>({ id: null, name: '', url: '', events: [] })
const headersText = ref('{}')

const secretVisible = ref(false)
const secretValue = ref('')

const delVisible = ref(false)
const deliveries = ref<any[]>([])

const delTag = (s: string) => ({ success: 'success', failed: 'danger', retrying: 'warning', pending: 'info' } as any)[s] || 'info'
const delLabel = (s: string) => ({ success: '成功', failed: '失败', retrying: '重试中', pending: '待投递' } as any)[s] || s

async function loadSubs() {
  loading.value = true
  try {
    const res = unwrap(await request({ url: '/webhooks', method: 'get', params: { size: 100 } }))
    subs.value = res.list || []
  } finally { loading.value = false }
}

function openDialog() {
  form.value = { id: null, name: '', url: '', events: [] }
  headersText.value = '{}'
  visible.value = true
}

function parseHeaders(): Record<string, string> {
  try { return JSON.parse(headersText.value || '{}') } catch { return {} }
}

async function saveSub() {
  if (!form.value.name || !form.value.url) { ElMessage.warning('请填写名称和回调 URL'); return }
  let headers: Record<string, string> = {}
  try { headers = parseHeaders() } catch { ElMessage.warning('附加头不是合法 JSON'); return }
  saving.value = true
  try {
    const body = { name: form.value.name, url: form.value.url, events: form.value.events, headers }
    if (form.value.id) {
      const res = unwrap(await request({ url: `/webhooks/${form.value.id}`, method: 'put', data: body }))
      ElMessage.success('已更新')
      if (res.secret) { secretValue.value = res.secret; secretVisible.value = true }
    } else {
      const res = unwrap(await request({ url: '/webhooks', method: 'post', data: body }))
      secretValue.value = res.secret
      secretVisible.value = true
      ElMessage.success('订阅已创建')
    }
    visible.value = false
    loadSubs()
  } catch (e: any) { ElMessage.error(e?.response?.data?.detail || '保存失败') }
  finally { saving.value = false }
}

async function rotateSecret(row: any) {
  const res = unwrap(await request({ url: `/webhooks/${row.id}`, method: 'put', data: { rotate_secret: true } }))
  secretValue.value = res.secret
  secretVisible.value = true
  loadSubs()
}

async function removeSub(row: any) {
  await ElMessageBox.confirm(`确认删除订阅「${row.name}」？`, '提示', { type: 'warning' })
  await request({ url: `/webhooks/${row.id}`, method: 'delete' })
  ElMessage.success('已删除')
  loadSubs()
}

async function viewDeliveries(row: any) {
  const res = unwrap(await request({ url: `/webhooks/${row.id}/deliveries`, method: 'get', params: { size: 100 } }))
  deliveries.value = res.list || []
  delVisible.value = true
}

onMounted(loadSubs)
</script>

<style scoped>
.panel { margin-bottom: 12px; }
.bar { margin-bottom: 12px; display: flex; align-items: center; gap: 8px; }
.title { font-weight: 600; font-size: 15px; }
</style>
