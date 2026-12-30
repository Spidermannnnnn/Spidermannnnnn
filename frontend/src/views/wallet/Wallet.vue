<template>
  <div class="wallet-page">
    <el-card>
      <template #header>
        <div class="flex justify-between">
          <span>用户钱包</span>
          <el-button type="primary" @click="openAdjustDialog">调整余额</el-button>
        </div>
      </template>
      <div class="balance-info">
        <p class="text-xl">当前余额：<span class="text-primary">{{ wallet.balance }}</span></p>
        <p>租户ID：{{ wallet.tenant_id }} | 用户ID：{{ wallet.user_id }}</p>
      </div>
    </el-card>

    <el-card class="mt-4">
      <template #header>钱包流水</template>
      <el-table :data="recordList" border>
        <el-table-column label="变动金额" prop="amount" />
        <el-table-column label="变动后余额" prop="balance_after" />
        <el-table-column label="类型" prop="type" />
        <el-table-column label="关联订单" prop="relate_order_no" />
        <el-table-column label="备注" prop="remark" />
        <el-table-column label="时间" prop="created_at" />
      </el-table>
      <el-pagination
        v-model:current-page="page"
        v-model:page-size="size"
        :total="total"
        @change="loadRecord"
        class="mt-4"
      />
    </el-card>

    <el-dialog v-model="adjustVisible" title="余额调整">
      <el-form :model="form">
        <el-form-item label="变动金额">
          <el-input v-model="form.amount" type="number" placeholder="正数充值，负数扣减" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="form.remark" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="adjustVisible=false">取消</el-button>
        <el-button type="primary" @click="submitAdjust">确认</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from "vue";
import { getWallet, adjustWallet, getWalletRecord } from "@/api/wallet";
import { ElMessage } from "element-plus";

const wallet = ref<any>({ balance: 0 });
const adjustVisible = ref(false);
const form = ref({ amount: 0, remark: "" });
const tenantId = ref(1);
const userId = ref(1);

const recordList = ref<any[]>([]);
const page = ref(1);
const size = ref(10);
const total = ref(0);

async function loadWallet() {
  const res = await getWallet(tenantId.value, userId.value);
  wallet.value = res.data;
}

async function loadRecord() {
  const res = await getWalletRecord(tenantId.value, userId.value, page.value, size.value);
  recordList.value = res.data.list;
  total.value = res.data.total;
}

function openAdjustDialog() {
  form.value = { amount: 0, remark: "" };
  adjustVisible.value = true;
}

async function submitAdjust() {
  await adjustWallet(tenantId.value, userId.value, form.value);
  adjustVisible.value = false;
  ElMessage.success("操作成功");
  await loadWallet();
  await loadRecord();
}

onMounted(async () => {
  await loadWallet();
  await loadRecord();
});
</script>

<style scoped>
.balance-info {
  padding: 16px 0;
}
.text-xl {
  font-size: 22px;
}
.text-primary {
  color: #409eff;
  font-weight: bold;
}
.mt-4 {
  margin-top:16px;
}
</style>

