<template>
  <div class="order-page">
    <div class="order-header">
      <el-select v-model="filterStatus" clearable placeholder="订单状态" @change="loadList">
        <el-option label="待支付" value="pending"/>
        <el-option label="已支付" value="paid"/>
        <el-option label="已取消" value="cancel"/>
      </el-select>
    </div>
    <el-table :data="orderList" border stripe>
      <el-table-column prop="order_no" label="订单号" />
      <el-table-column prop="tenant_id" label="租户ID" />
      <el-table-column prop="amount" label="金额" />
      <el-table-column prop="status" label="状态">
        <template #default="scope">
          <el-tag :type="scope.row.status==='paid'?'success':scope.row.status==='pending'?'warning':'info'">
            {{ scope.row.status }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="created_at" label="创建时间" />
    </el-table>
    <el-empty v-if="orderList.length===0" description="暂无订单" />
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from "vue";
import { getRechargeOrderListApi } from "@/api/rechargeOrder";
const orderList = ref<any[]>([]);
const filterStatus = ref("");

const loadList = async () => {
  const res: any = await getRechargeOrderListApi();
  const arr: any[] = Array.isArray(res) ? res : (res.list || res.items || []);
  if(filterStatus.value) orderList.value = arr.filter((i:any)=>i.status===filterStatus.value);
  else orderList.value = arr;
};
onMounted(()=>loadList());
</script>
<style scoped>
.order-page {padding:16px;}
.order-header {margin-bottom:16px;}
</style>

