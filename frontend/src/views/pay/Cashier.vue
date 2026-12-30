<template>
  <el-dialog v-model="visible" title="充值收银台" width="460px" @close="stopPoll">
    <!-- 步骤1：选金额 -->
    <div v-if="step === 1">
      <div class="amt-grid">
        <el-button v-for="a in presets" :key="a" :type="picked === a ? 'primary' : 'default'"
                   @click="picked = a">{{ a }} 元</el-button>
      </div>
      <el-input-number v-model="picked" :min="1" :max="5000" :step="10" style="width:100%;margin-top:12px" />
      <div class="tip">实际转账金额会带 <b>随机尾数</b>（如 {{ picked }}.37），用于自动对账，请勿手动改整数</div>

      <el-radio-group v-model="channel" style="margin-top:14px;width:100%">
        <el-radio-button label="wechat_personal">微信个人码</el-radio-button>
        <el-radio-button label="alipay_personal">支付宝个人码</el-radio-button>
      </el-radio-group>

      <template #footer>
        <el-button @click="visible = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="createOrder">生成收款单</el-button>
      </template>
    </div>

    <!-- 步骤2：扫码付款 + 轮询 -->
    <div v-else class="pay-box">
      <div class="pay-amt">￥{{ order.pay_tail ?? order.amount }}</div>
      <div class="pay-sub">订单号 {{ order.order_no }}</div>

      <el-image :src="order.qrcode_url" fit="contain" class="qr"
                :preview-src-list="[order.qrcode_url]">
        <template #error><div class="qr-ph">收款码未配置<br /><span>后端 pay_channel.config.qrcode_url</span></div></template>
      </el-image>

      <div class="tip">
        请打开<b>{{ channel === 'wechat_personal' ? '微信' : '支付宝' }}</b>扫一扫，
        <b>严格按上面金额</b>转账（含尾数）。到账后本页自动跳转。
      </div>

      <el-upload :action="uploadUrl" :headers="uploadHeaders" :show-file-list="false"
                 :on-success="onProofOk" accept="image/*">
        <el-button link type="primary">上传付款凭证（卡住了点这里，转人工核销）</el-button>
      </el-upload>

      <div class="poll">状态：<el-tag :type="tagType">{{ statusText }}</el-tag>
        <span v-if="left > 0" class="cd">{{ left }}s 后自动刷新</span>
      </div>

      <template #footer>
        <el-button @click="back">返回</el-button>
        <el-button v-if="isDev" link @click="sim">🧪 模拟到账(开发)</el-button>
        <el-button type="primary" @click="manualCheck">我已支付，查一下</el-button>
      </template>
    </div>
  </el-dialog>
</template>

<script setup lang="ts">
import { ref, computed, onUnmounted } from "vue"
import { ElMessage } from "element-plus"
import request from "@/utils/request"
import { createPersonalOrder, queryRechargeOrder, submitProof, devSim } from "@/api/cashier"

const visible = defineModel<boolean>({ required: true })
const emit = defineEmits<{ (e: "paid", orderNo: string): void }>()

const presets = [10, 30, 50, 100, 200, 500]
const picked = ref<number>(10)
const channel = ref("wechat_personal")
const step = ref(1)
const creating = ref(false)
const order = ref<any>({})
const status = ref("pending")
const left = ref(300)
let timer: any = null

const isDev = import.meta.env.DEV
const uploadUrl = computed(() => `${import.meta.env.VITE_API_BASE_URL || ""}/api/v1/upload`)
const uploadHeaders = computed(() => ({
  Authorization: `Bearer ${localStorage.getItem("token") || ""}`,
}))

const statusText = computed(() => ({
  pending: "等待付款", success: "已到账", closed: "已关闭", failed: "失败",
} as any)[status.value] || status.value)
const tagType = computed(() =>
  status.value === "success" ? "success" : status.value === "pending" ? "warning" : "danger")

async function createOrder() {
  creating.value = true
  try {
    const r: any = await createPersonalOrder(picked.value, channel.value)
    order.value = r
    status.value = r.status || "pending"
    step.value = 2
    left.value = 300
    startPoll()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || "下单失败")
  } finally {
    creating.value = false
  }
}

function startPoll() {
  stopPoll()
  timer = setInterval(async () => {
    left.value -= 3
    try {
      const r: any = await queryRechargeOrder(order.value.order_no)
      status.value = r.status
      if (r.status === "success") {
        stopPoll()
        ElMessage.success("充值到账！")
        emit("paid", order.value.order_no)
        setTimeout(() => (visible.value = false), 800)
      }
    } catch { /* 忽略单轮失败 */ }
    if (left.value <= 0) {
      stopPoll()
      ElMessage.warning("超时未检测到到账，可上传凭证转人工核销")
    }
  }, 3000)
}
function stopPoll() { if (timer) { clearInterval(timer); timer = null } }

async function manualCheck() {
  try {
    const r: any = await queryRechargeOrder(order.value.order_no)
    status.value = r.status
    if (r.status === "success") { ElMessage.success("已到账"); emit("paid", r.order_no); visible.value = false }
    else ElMessage.info("还没检测到，确认转的是含尾数金额吗？")
  } catch { ElMessage.error("查询失败") }
}

async function onProofOk(res: any) {
  const url = res?.url || res?.data?.url || ""
  try {
    await submitProof(order.value.order_no, url, "")
    ElMessage.success("凭证已提交，管理员核销后自动到账")
    left.value = 120
    startPoll()
  } catch { ElMessage.error("提交失败") }
}

async function sim() {
  try {
    await devSim(order.value.order_no, order.value.pay_tail ?? order.value.amount, channel.value)
    ElMessage.success("已模拟到账")
    manualCheck()
  } catch (e: any) { ElMessage.error(e?.response?.data?.detail || "模拟失败") }
}

function back() { stopPoll(); step.value = 1 }

onUnmounted(stopPoll)
defineExpose({ open: () => (visible.value = true) })
</script>

<style scoped>
.amt-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px }
.tip { font-size: 12px; color: #909399; margin-top: 10px; line-height: 1.6 }
.pay-box { text-align: center }
.pay-amt { font-size: 34px; font-weight: 700; color: #f56c6c }
.pay-sub { font-size: 12px; color: #909399; margin-bottom: 10px }
.qr { width: 200px; height: 200px; margin: 8px auto; display: block; border: 1px dashed #dcdfe6; border-radius: 6px }
.qr-ph { width: 200px; height: 200px; display: flex; flex-direction: column; align-items: center; justify-content: center;
         color: #c0c4cc; font-size: 13px }
.qr-ph span { font-size: 11px }
.poll { margin-top: 12px; font-size: 13px }
.cd { margin-left: 10px; color: #909399 }
</style>
