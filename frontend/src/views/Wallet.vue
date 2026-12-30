<template>
  <div class="wallet-page">
    <el-card class="wallet-card">
      <div class="balance">当前余额：{{ balance }}</div>
    </el-card>
    <el-table :data="billList" border stripe style="margin-top:16px">
      <el-table-column prop="type" label="类型" />
      <el-table-column prop="amount" label="变动金额" />
      <el-table-column prop="remark" label="备注" />
      <el-table-column prop="created_at" label="时间" />
    </el-table>
    <el-empty v-if="billList.length===0" description="暂无账单记录" />
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from "vue";
import { getWalletInfoApi, getBillListApi } from "@/api/wallet";
const balance = ref(0);
const billList = ref<any[]>([]);

const loadData = async () => {
  const wallet = await getWalletInfoApi();
  balance.value = wallet.balance;
  const res: any = await getBillListApi();
  billList.value = Array.isArray(res) ? res : res?.list || [];
};
onMounted(()=>loadData());
</script>
<style scoped>
.wallet-page {padding:16px;}
.wallet-card {padding:16px;}
.balance {font-size:24px;font-weight:bold;color:#409eff;}
</style>

