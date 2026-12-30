<template>
  <el-card>
    <template #header>
      <span>充值订单</span>
    </template>
    <el-table :data="tableData" border>
      <el-table-column prop="id" label="订单ID"/>
      <el-table-column prop="tenant_id" label="租户ID"/>
      <el-table-column prop="plan_id" label="套餐ID"/>
      <el-table-column prop="amount" label="金额"/>
      <el-table-column prop="status" label="状态"/>
      <el-table-column label="操作">
        <el-button link v-if="row.status==='pending'" @click="paySuccess(row.id)">模拟支付成功</el-button>
      </el-table-column>
    </el-table>
  </el-card>
</template>

<script setup lang="ts">
import { ref, onMounted } from "vue";
import { ElMessage } from "element-plus";
import { paySuccess } from "@/api/plan";
const tableData = ref<any[]>([])

async function load() {
  // 你后续可以补一个订单列表接口，这里先占位
  tableData.value = []
}
async function paySuccess(orderId: number) {
  await paySuccess(orderId)
  ElMessage.success("订单已标记支付成功，套餐生效")
  await load()
}
onMounted(load)
</script>

