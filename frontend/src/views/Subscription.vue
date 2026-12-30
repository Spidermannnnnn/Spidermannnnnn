<template>
  <el-card title="套餐与计费">
    <div class="my-quota">
      <h3>我的配额</h3>
      <p>本地出片额度：<b>{{sub?.remaining_render_minutes || 0}}</b> 分钟
        <span class="hint">（本机 GPU 出片，按分钟扣，成本约 0.14 元/分钟）</span></p>
      <p>云端出片额度：<b>{{sub?.remaining_cloud_seconds || 0}}</b> 秒
        <span class="hint">（云端 API 出片，按秒扣，单价 {{cloud.price_per_sec}} 元/秒，与分钟互不相通）</span></p>
      <p>剩余存储：{{sub?.remaining_storage_gb || 0}} GB</p>
      <p>到期时间：{{sub?.expire_at || '-'}}</p>
    </div>

    <el-divider />
    <h3>购买云端秒数</h3>
    <p class="hint">
      云端成本约 {{cloud.cost_per_sec}} 元/秒，售价 {{cloud.price_per_sec}} 元/秒；
      单次至少 {{cloud.min_purchase_sec}} 秒，从钱包余额扣款。
    </p>
    <el-space>
      <el-input-number v-model="buySec" :min="cloud.min_purchase_sec || 10" :step="10" :precision="0" />
      <span>秒 ≈ <b>{{(buySec * (cloud.price_per_sec || 1.8)).toFixed(2)}}</b> 元</span>
      <el-button type="primary" :loading="buying" @click="onBuyCloud">立即购买</el-button>
    </el-space>

    <el-divider />
    <h3>套餐列表</h3>
    <el-row :gutter="16">
      <el-col v-for="p in planList" :key="p.id" span="6">
        <el-card shadow="hover">
          <h4>{{p.name}}</h4>
          <p>月付：{{p.price_month}} ｜ 年付：{{p.price_year}}</p>
          <p>本地出片：{{p.render_minutes}} 分钟</p>
          <p>云端出片：{{p.cloud_seconds || 0}} 秒</p>
          <p>存储：{{p.storage_gb}} GB</p>
          <el-button @click="buy(p.id, 'month')">开通月套餐</el-button>
          <el-button @click="buy(p.id, 'year')">开通年套餐</el-button>
        </el-card>
      </el-col>
    </el-row>
    <el-divider />
    <h3>扣费记录</h3>
    <el-table :data="billingList" border stripe>
      <el-table-column prop="consume_type" label="类型" />
      <el-table-column prop="consume_minutes" label="消耗时长" />
      <el-table-column prop="remark" label="备注" />
      <el-table-column prop="created_at" label="时间" />
    </el-table>
  </el-card>
</template>
<script setup lang="ts">
import {ref, onMounted} from 'vue'
import {getPlanList, buyPlan, getMySub, getBillingLog, getCloudPrice, buyCloudSeconds} from '@/api/subscription'
import {ElMessage} from 'element-plus'

const planList = ref<any[]>([])
const sub = ref<any>(null)
const billingList = ref<any[]>([])
const cloud = ref<any>({price_per_sec: 1.8, cost_per_sec: 0.605, min_purchase_sec: 10})
const buySec = ref(30)
const buying = ref(false)

async function load() {
  const [pRes, sRes, bRes, cRes] = await Promise.all([getPlanList(), getMySub(), getBillingLog(), getCloudPrice()])
  planList.value = pRes.data
  sub.value = sRes.data
  billingList.value = bRes.data
  cloud.value = cRes.data
  buySec.value = Math.max(cloud.value.min_purchase_sec || 10, buySec.value)
}
async function buy(planId: number, cycle: 'month'|'year') {
  await buyPlan(planId, cycle)
  ElMessage.success("套餐开通成功")
  load()
}
async function onBuyCloud() {
  buying.value = true
  try {
    const r = await buyCloudSeconds(buySec.value)
    ElMessage.success(`已购买 ${r.data.seconds} 秒，扣 ${r.data.price} 元，当前云端额度 ${r.data.remaining_cloud_seconds} 秒`)
    load()
  } catch (e: any) {
    ElMessage.error(e?.response?.data?.detail || '购买失败')
  } finally {
    buying.value = false
  }
}
onMounted(()=>load())
</script>
<style scoped>
.my-quota {margin-bottom:16px;}
.hint {color:#909399;font-size:12px;margin-left:6px;}
</style>
