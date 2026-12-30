<template>
  <div class="admin-redeem">
    <el-card title="生成兑换码">
      <el-form :model="form" label-width="120px">
        <el-form-item label="赠送渲染时长(min)">
          <el-input v-model.number="form.gift_render_min"></el-input>
        </el-form-item>
        <el-form-item label="赠送AI次数">
          <el-input v-model.number="form.gift_ai_count"></el-input>
        </el-form-item>
        <el-form-item label="赠送存储(G)">
          <el-input v-model.number="form.gift_storage_gb"></el-input>
        </el-form-item>
        <el-form-item label="有效期(天)">
          <el-input v-model.number="form.expire_days"></el-input>
        </el-form-item>
        <el-form-item label="最大使用次数">
          <el-input v-model.number="form.max_use_times"></el-input>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="form.remark"></el-input>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="createCode">生成</el-button>
        </el-form-item>
      </el-form>
      <el-alert v-if="newCode" title="生成成功：{{ newCode }}" type="success" copy />
    </el-card>

    <el-card title="兑换码列表" style="margin-top:20px">
      <el-table :data="tableData" border>
        <el-table-column prop="code" label="兑换码"></el-table-column>
        <el-table-column prop="gift_render_min" label="渲染赠送"></el-table-column>
        <el-table-column prop="gift_ai_count" label="AI赠送"></el-table-column>
        <el-table-column prop="gift_storage_gb" label="存储赠送"></el-table-column>
        <el-table-column prop="used_times" label="已用/上限">
          <template #default="scope">{{ scope.row.used_times }}/{{ scope.row.max_use_times }}</template>
        </el-table-column>
        <el-table-column prop="expire_at" label="过期时间"></el-table-column>
        <el-table-column prop="remark" label="备注"></el-table-column>
        <el-table-column label="操作">
          <el-button type="danger" @click="disableCode(scope.row.id)">作废</el-button>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import {ref, onMounted} from 'vue'
import axios from '@/api/request'
const form = ref({
  gift_render_min: 0,
  gift_ai_count: 0,
  gift_storage_gb: 0,
  expire_days: 30,
  max_use_times: 1,
  remark: ""
})
const newCode = ref("")
const tableData = ref([])

const loadList = async ()=>{
  const res = await axios.get("/admin/redeem/list")
  tableData.value = res.data
}
const createCode = async ()=>{
  const res = await axios.post("/admin/redeem/create", form.value)
  newCode.value = res.data.code
  loadList()
}
const disableCode = async (id)=>{
  await axios.post(`/admin/redeem/disable/${id}`)
  loadList()
}
onMounted(()=>loadList())
</script>
<style scoped>
.admin-redeem{padding:20px}
</style>

