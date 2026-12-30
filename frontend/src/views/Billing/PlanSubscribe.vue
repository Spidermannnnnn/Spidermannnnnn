<template>
  <div class="billing-container">
    <div class="header">
      <h2>套餐订阅</h2>
      <el-card class="wallet-card">
        <div class="wallet-row">
          <span>账户余额</span>
          <span class="money">¥{{ wallet.balance }}</span>
          <el-button type="primary" @click="openRecharge">充值</el-button>
          <el-button type="success" @click="openRedeem">兑换码</el-button>
        </div>
      </el-card>
    </div>

    <!-- 额度预警弹窗 -->
    <el-dialog v-model="quotaWarningVisible" title="额度预警" width="420px">
      <div class="warning-text">
        <el-icon color="#E6A23C"><Warning /></el-icon>
        <span>{{ quotaWarningMsg }}</span>
      </div>
      <template #footer>
        <el-button @click="quotaWarningVisible=false">稍后</el-button>
        <el-button type="primary" @click="quotaWarningVisible=false">去订阅套餐</el-button>
      </template>
    </el-dialog>

    <div class="plan-list">
      <el-card v-for="item in planList" :key="item.id" class="plan-card">
        <h3>{{ item.name }}</h3>
        <div class="price">
          <span class="month">¥{{ item.price_month }} /月</span>
          <span class="year">¥{{ item.price_year }} /年</span>
        </div>
        <div class="feat">
          <p>渲染时长：{{ item.render_min }} 分钟</p>
          <p>AI调用次数：{{ item.ai_count }} 次</p>
          <p>存储容量：{{ item.storage_gb }} GB</p>
          <p>子账号上限：{{ item.sub_account }}</p>
        </div>
        <el-button type="primary" @click="subscribe(item, 'month')">按月订阅</el-button>
        <el-button type="success" @click="subscribe(item, 'year')">按年订阅</el-button>
      </el-card>
    </div>

    <!-- 充值弹窗 -->
    <el-dialog v-model="rechargeVisible" title="账户充值" width="400px">
      <el-input-number v-model="rechargeAmount" :min="1" :max="9999" label="充值金额"></el-input-number>
      <template #footer>
        <el-button @click="rechargeVisible=false">取消</el-button>
        <el-button type="primary" @click="doRecharge" :loading="rechargeLoading">提交充值</el-button>
      </template>
    </el-dialog>

    <!-- 兑换码弹窗 -->
    <el-dialog v-model="redeemVisible" title="兑换码" width="400px">
      <el-input v-model="redeemCode" placeholder="输入兑换码"></el-input>
      <template #footer>
        <el-button @click="redeemVisible=false">取消</el-button>
        <el-button type="primary" @click="useRedeem">立即兑换</el-button>
      </template>
    </el-dialog>

    <!-- 账单列表 -->
    <el-card title="账单流水" style="margin-top:20px">
      <el-table :data="billList" border>
        <el-table-column prop="type" label="类型"></el-table-column>
        <el-table-column prop="amount" label="金额"></el-table-column>
        <el-table-column prop="remark" label="备注"></el-table-column>
        <el-table-column prop="created_at" label="时间"></el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { ref, onMounted, watch } from 'vue'
import { Warning } from '@element-plus/icons-vue'
import axios from '@/api/request'

const tenantId = ref(1)
const wallet = ref({ balance: 0 })
const planList = ref([])
const billList = ref([])

const rechargeVisible = ref(false)
const rechargeAmount = ref(100)
const rechargeLoading = ref(false)
let pollTimer = null

const redeemVisible = ref(false)
const redeemCode = ref('')

const quotaWarningVisible = ref(false)
const quotaWarningMsg = ref('')

const openRecharge = () => {
  rechargeAmount.value = 100
  rechargeVisible.value = true
}
const openRedeem = () => {
  redeemCode.value = ''
  redeemVisible.value = true
}

// 创建充值订单
const doRecharge = async () => {
  rechargeLoading.value = true
  try {
    const res = await axios.post('/wallet/create', { tenant_id: tenantId.value, amount: rechargeAmount.value })
    const { order_no, pay_url } = res.data
    window.open(pay_url)
    rechargeVisible.value = false
    // 开始轮询订单状态
    startPoll(order_no)
  } catch (e) {
    alert(e.response?.data?.detail || '充值失败')
  } finally {
    rechargeLoading.value = false
  }
}

// 轮询订单状态
const startPoll = (orderNo) => {
  if (pollTimer) clearInterval(pollTimer)
  pollTimer = setInterval(async () => {
    try {
      const res = await axios.get(`/wallet/status/${orderNo}`)
      if (res.data.status === 'success') {
        clearInterval(pollTimer)
        pollTimer = null
        alert('✅ 充值成功！')
        loadWallet()
        loadBill()
      }
    } catch (err) {
      console.error('轮询失败', err)
    }
  }, 2000)
}

// 兑换
const useRedeem = async () => {
  try {
    await axios.post('/redeem/use', { tenant_id: tenantId.value, code: redeemCode.value })
    alert('兑换成功！')
    redeemVisible.value = false
    loadWallet()
    loadBill()
  } catch (e) {
    alert(e.response?.data?.detail || '兑换失败')
  }
}

const loadWallet = async () => {
  // 这里可以对接余额接口，现在模拟
  wallet.value.balance += rechargeAmount.value
}
const loadPlan = async () => {
  planList.value = [
    { id:1, name:'基础版', price_month:99, price_year:999, render_min:300, ai_count:5000, storage_gb:20, sub_account:2 },
    { id:2, name:'专业版', price_month:199, price_year:1999, render_min:1000, ai_count:20000, storage_gb:50, sub_account:5 }
  ]
}
const loadBill = async () => {
  const res = await axios.get('/bill/list')
  billList.value = res.data
}
const subscribe = async (plan, cycle) => {
  alert(`订阅套餐：${plan.name}，周期${cycle}`)
}

onMounted(()=>{
  loadPlan()
  loadBill()
  window.addEventListener('quota-warning', (e)=>{
    quotaWarningMsg.value = e.detail
    quotaWarningVisible.value = true
  })
})
</script>
<style scoped>
.billing-container{padding:20px}
.wallet-row{display:flex;gap:16px;align-items:center}
.money{font-size:24px;color:#f56c6c;font-weight:bold}
.plan-list{display:grid;grid-template-columns: repeat(auto-fill,280px);gap:16px;margin-bottom:20px}
.plan-card{display:flex;flex-direction:column;gap:12px}
.price{display:flex;gap:12px}
.month{color:#666}
.year{color:#409eff}
.feat p{margin:4px 0}
.warning-text{display:flex;align-items:center;gap:8px;font-size:16px}
</style>

