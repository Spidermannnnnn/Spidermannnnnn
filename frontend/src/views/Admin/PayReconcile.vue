<template>
  <div class="pay-reconcile">
    <h2>支付核销管理</h2>
    <a-row :gutter="16" style="margin-bottom:16px">
      <a-col :span="6" v-for="s in stats" :key="s.status">
        <a-card>
          <a-statistic :title="statusLabel(s.status)" :value="s.count" />
          <div>合计: ¥{{ s.total_amount }}</div>
        </a-card>
      </a-col>
    </a-row>
    <a-table :columns="columns" :data-source="list" row-key="order_no" :pagination="pagination">
      <template #bodyCell="{ column, record }">
        <template v-if="column.key==='amount'">¥{{ record.amount }}</template>
        <template v-if="column.key==='action'">
          <a-space>
            <a-button type="primary" size="small" @click="confirm(record)">核销</a-button>
            <a-button danger size="small" @click="reject(record)">驳回</a-button>
          </a-space>
        </template>
      </template>
    </a-table>
    <a-modal v-model:open="modalVisible" title="核销" @ok="doConfirm">
      <a-input v-model:value="reason" placeholder="原因（选填）" />
    </a-modal>
  </div>
</template>
<script setup>
import { ref, onMounted } from 'vue'
import { message } from 'ant-design-vue'
import axios from '@/utils/request'
const stats = ref([]), list = ref([]), modalVisible = ref(false), reason = ref(''), cur = ref(null)
const pagination = ref({ pageSize: 20, total: 0 })
const columns = [
  { title:'订单号', dataIndex:'order_no' }, { title:'金额', key:'amount' },
  { title:'用户ID', dataIndex:'user_id' }, { title:'租户ID', dataIndex:'tenant_id' },
  { title:'流水号', dataIndex:'trade_no' }, { title:'时间', dataIndex:'created_at' },
  { title:'操作', key:'action' },
]
const statusLabel = s => ({pending:'待核销',confirmed:'已确认',refunded:'已退款',cancelled:'已取消'}[s]||s)
async function load() {
  const [s,p] = await Promise.all([axios.get('/api/admin/pay/reconcile'), axios.get('/api/admin/pay/pending')])
  stats.value = s.data; list.value = p.data.items; pagination.value.total = p.data.total
}
function confirm(r){ cur.value=r; modalVisible.value=true; reason.value='' }
async function doConfirm(){ await axios.post('/api/admin/pay/confirm',{order_no:cur.value.order_no,reason:reason.value}); message.success('核销成功'); modalVisible.value=false; load() }
onMounted(load)
</script>
