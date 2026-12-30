<template>
  <div class="billing-page">
    <el-row :gutter="16">
      <el-col :span="8">
        <el-card shadow="hover" class="kpi">
          <div class="label">账户余额</div>
          <div class="num">¥{{ info.balance?.toFixed(2) }}</div>
          <div class="ops">
            <el-button type="primary" size="small" @click="openRecharge">充值</el-button>
            <el-button size="small" @click="openRedeem">兑换码</el-button>
          </div>
        </el-card>
      </el-col>
      <el-col :span="8">
        <el-card shadow="hover" class="kpi">
          <div class="label">当前套餐</div>
          <div class="num">{{ info.plan_name }}</div>
          <div class="sub">到期：{{ info.plan_expire_at ? info.plan_expire_at.slice(0, 10) : '—' }}</div>
        </el-card>
      </el-col>
      <el-col :span="8">
        <el-card shadow="hover" class="kpi">
          <div class="label">剩余渲染额度</div>
          <div class="num">{{ info.remaining_render_minutes }} 分钟</div>
          <div class="sub">存储 {{ info.remaining_storage_gb }} GB</div>
        </el-card>
      </el-col>
    </el-row>

    <el-card shadow="never" class="block">
      <template #header><span>套餐</span></template>
      <el-table :data="info.packages" stripe>
        <el-table-column prop="name" label="套餐" min-width="130" />
        <el-table-column label="月付" width="110">
          <template #default="{ row }">¥{{ row.price_month.toFixed(2) }}</template>
        </el-table-column>
        <el-table-column label="年付" width="110">
          <template #default="{ row }">¥{{ row.price_year.toFixed(2) }}</template>
        </el-table-column>
        <el-table-column prop="render_minutes" label="渲染额度(分钟)" width="140" />
        <el-table-column prop="ai_count" label="AI调用次数" width="120" />
        <el-table-column prop="storage_gb" label="存储(GB)" width="100" />
        <el-table-column prop="sub_account_max" label="子账号" width="90" />
        <el-table-column label="操作" width="200">
          <template #default="{ row }">
            <el-button type="primary" size="small" :loading="buying === row.id + ':month'" @click="buy(row, 'month')">按月</el-button>
            <el-button type="success" size="small" :loading="buying === row.id + ':year'" @click="buy(row, 'year')">按年</el-button>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <el-card shadow="never" class="block">
      <template #header><span>消费明细（钱包流水）</span></template>
      <el-table :data="info.bills" stripe empty-text="暂无流水">
        <el-table-column prop="type_label" label="类型" width="110" />
        <el-table-column label="金额" width="120">
          <template #default="{ row }">
            <span :class="row.amount >= 0 ? 'in' : 'out'">
              {{ row.amount >= 0 ? '+' : '' }}{{ row.amount.toFixed(2) }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="变动后余额" width="130">
          <template #default="{ row }">{{ row.balance_after != null ? row.balance_after.toFixed(2) : '—' }}</template>
        </el-table-column>
        <el-table-column prop="remark" label="备注" min-width="220" />
        <el-table-column prop="time" label="时间" width="150" />
      </el-table>
    </el-card>

    <el-card shadow="never" class="block">
      <template #header><span>额度记录</span></template>
      <el-table :data="info.usage" stripe empty-text="暂无额度变动">
        <el-table-column prop="consume_type" label="类型" width="110" />
        <el-table-column prop="consume_minutes" label="分钟" width="100" />
        <el-table-column prop="consume_gb" label="存储(GB)" width="110" />
        <el-table-column prop="remark" label="备注" min-width="220" />
        <el-table-column prop="created_at" label="时间" width="200" />
      </el-table>
    </el-card>

    <el-dialog v-model="rechargeVisible" title="账户充值" width="420px">
      <el-input-number v-model="rechargeAmount" :min="1" :max="99999" :step="100" />
      <div class="hint">当前支付通道：{{ provider || 'mock' }}</div>
      <template #footer>
        <el-button @click="rechargeVisible = false">取消</el-button>
        <el-button type="primary" :loading="rechargeLoading" @click="doRecharge">提交充值</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="payVisible" title="支付" width="460px">
      <div v-if="payParams.provider === 'wxpay'">
        <p>微信 Native：把下面内容生成二维码后扫码支付</p>
        <el-input v-model="payParams.code_url" readonly type="textarea" :rows="3" />
      </div>
      <div v-else-if="payParams.provider === 'alipay'">
        <p>支付宝当面付：把下面内容生成二维码后扫码支付</p>
        <el-input v-model="payParams.qr_code" readonly type="textarea" :rows="3" />
      </div>
      <div v-else>{{ payParams.tips || '等待支付' }}</div>
      <template #footer>
        <el-button @click="payVisible = false">关闭</el-button>
        <el-button type="primary" @click="pollOnce">我已支付，刷新状态</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="redeemVisible" title="兑换码" width="420px">
      <el-input v-model="redeemCode" placeholder="输入兑换码" />
      <template #footer>
        <el-button @click="redeemVisible = false">取消</el-button>
        <el-button type="primary" :loading="redeemLoading" @click="useRedeem">立即兑换</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { reactive, ref, onMounted, onUnmounted } from 'vue'
import { ElMessage } from 'element-plus'
import request from '@/utils/request'

const info = reactive({
  balance: 0,
  plan_name: '未订阅',
  plan_expire_at: null,
  remaining_render_minutes: 0,
  remaining_storage_gb: 0,
  packages: [],
  bills: [],
  usage: []
})

const provider = ref('')
const buying = ref('')
const rechargeVisible = ref(false)
const rechargeAmount = ref(100)
const rechargeLoading = ref(false)
const payVisible = ref(false)
const payParams = reactive({ provider: '', code_url: '', qr_code: '', tips: '', order_no: '' })
const redeemVisible = ref(false)
const redeemCode = ref('')
const redeemLoading = ref(false)
let pollTimer = null
let pollCount = 0

async function load() {
  try {
    const data = await request.get('/billing/info')
    Object.assign(info, data)
  } catch (e) {
    // 401 已由拦截器跳登录，这里只兜住网络/500
    if (e.response?.status && e.response.status !== 401) {
      ElMessage.error(e.response?.data?.detail || '计费数据加载失败')
    }
  }
}

async function buy(plan, cycle) {
  buying.value = `${plan.id}:${cycle}`
  try {
    const res = await request.post('/billing/buy', { plan_id: plan.id, cycle })
    ElMessage.success(`${res.msg}：${res.plan_name}（${res.cycle === 'month' ? '月付' : '年付'}），扣款 ¥${res.price.toFixed(2)}`)
    await load()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '开通失败')
  } finally {
    buying.value = ''
  }
}

function openRecharge() {
  rechargeAmount.value = 100
  rechargeVisible.value = true
}

async function doRecharge() {
  rechargeLoading.value = true
  try {
    const order = await request.post('/recharge', { amount: rechargeAmount.value })
    const p = order.pay_params || {}
    provider.value = p.provider || ''
    rechargeVisible.value = false
    if (p.provider === 'mock') {
      // 开发沙箱：pay_url 是 POST 接口，不能 window.open（会 405），直接调用即到账
      await request.post(`/recharge/mock-pay?order_no=${order.order_no}`)
      ElMessage.success(`充值成功，¥${rechargeAmount.value.toFixed(2)} 已入账`)
      await load()
      return
    }
    Object.assign(payParams, { provider: p.provider || '', code_url: p.code_url || '', qr_code: p.qr_code || '', tips: p.tips || '', order_no: order.order_no })
    payVisible.value = true
    startPoll(order.order_no)
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '充值下单失败')
  } finally {
    rechargeLoading.value = false
  }
}

function startPoll(orderNo) {
  stopPoll()
  pollCount = 0
  pollTimer = setInterval(() => pollOnce(orderNo), 2000)
}

async function pollOnce(orderNo) {
  const no = orderNo || payParams.order_no
  if (!no) return
  try {
    const st = await request.get(`/recharge/${no}/status`)
    if (st.status === 'success') {
      ElMessage.success('支付成功，额度已到账')
      stopPoll()
      payVisible.value = false
      await load()
    } else if (++pollCount > 60) {
      stopPoll()
      ElMessage.warning('等待支付超时，订单仍在待支付状态')
    }
  } catch (e) {
    stopPoll()
  }
}

function stopPoll() {
  if (pollTimer) clearInterval(pollTimer)
  pollTimer = null
}

function openRedeem() {
  redeemCode.value = ''
  redeemVisible.value = true
}

async function useRedeem() {
  if (!redeemCode.value.trim()) return ElMessage.warning('请输入兑换码')
  redeemLoading.value = true
  try {
    const res = await request.post('/redeem/use', { code: redeemCode.value.trim() })
    ElMessage.success(`${res.msg}：+${res.add_render_minutes} 分钟 / +${res.add_storage_gb} GB`)
    redeemVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(e.response?.data?.detail || '兑换失败')
  } finally {
    redeemLoading.value = false
  }
}

onMounted(load)
onUnmounted(stopPoll)
</script>

<style scoped>
.billing-page { padding: 4px; }
.kpi .label { color: #909399; font-size: 13px; }
.kpi .num { font-size: 24px; font-weight: 700; color: #303133; margin: 8px 0; }
.kpi .sub { color: #909399; font-size: 12px; }
.kpi .ops { margin-top: 8px; }
.block { margin-top: 16px; }
.hint { color: #909399; font-size: 12px; margin-top: 8px; }
.in { color: #67c23a; }
.out { color: #f56c6c; }
</style>
