<template>
<div class="billing-page dark-page">
  <div class="page-header">
    <h2>计费与套餐</h2>
  </div>
  <el-row :gutter="20">
    <el-col :span="8">
      <el-card class="plan-card">
        <h3>基础版</h3>
        <div class="price">¥99 /月</div>
        <ul>
          <li>渲染任务：50次</li>
          <li>素材空间：10G</li>
          <li>支持直播</li>
        </ul>
        <el-button type="primary" @click="buy('basic')">立即购买</el-button>
      </el-card>
    </el-col>
    <el-col :span="8">
      <el-card class="plan-card">
        <h3>专业版</h3>
        <div class="price">¥299 /月</div>
        <ul>
          <li>渲染任务：300次</li>
          <li>素材空间：100G</li>
          <li>多租户子账号</li>
        </ul>
        <el-button type="primary" @click="buy('pro')">立即购买</el-button>
      </el-card>
    </el-col>
    <el-col :span="8">
      <el-card class="plan-card">
        <h3>企业版</h3>
        <div class="price">¥999 /月</div>
        <ul>
          <li>无限渲染</li>
          <li>500G存储</li>
          <li>专属推流节点</li>
        </ul>
        <el-button type="primary" @click="buy('enterprise')">立即购买</el-button>
      </el-card>
    </el-col>
  </el-row>
  <div style="margin-top:24px">
    <h3>订单记录</h3>
    <el-table :data="orderList" stripe>
      <el-table-column prop="orderNo" label="订单号"/>
      <el-table-column prop="plan" label="套餐"/>
      <el-table-column prop="amount" label="金额"/>
      <el-table-column prop="status" label="状态"/>
      <el-table-column prop="created_at" label="时间"/>
    </el-table>
  </div>
</div>
</template>
<script setup>
import {ref,onMounted} from 'vue'
import {createOrder,getOrderList} from '@/api/billing'
import {ElMessage} from 'element-plus'
const orderList = ref([])
const buy = async (plan)=>{
  const res = await createOrder({plan})
  ElMessage.success('订单创建，跳转支付')
  console.log(res.payUrl)
}
const load = async ()=> orderList.value = await getOrderList()
onMounted(()=> load())
</script>
<style scoped>
.dark-page{padding:16px;color:#eee}
.plan-card{background:#1e293b;color:#eee;border:none}
.price{font-size:24px;color:#f5a623;margin:12px 0}
</style>

