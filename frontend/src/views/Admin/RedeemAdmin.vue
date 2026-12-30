<template>
  <el-card title="兑换码管理（管理员）">
    <el-form :model="form" inline>
      <el-form-item label="新增渲染时长">
        <el-input v-model="form.add_render_minutes" type="number" />
      </el-form-item>
      <el-form-item label="新增存储GB">
        <el-input v-model="form.add_storage_gb" type="number" />
      </el-form-item>
      <el-form-item>
        <el-button type="primary" @click="genCode">生成兑换码</el-button>
      </el-form-item>
    </el-form>
    <el-divider />
    <el-table :data="tableData" border stripe>
      <el-table-column prop="code" label="兑换码" />
      <el-table-column prop="add_render_minutes" label="渲染时长" />
      <el-table-column prop="add_storage_gb" label="存储GB" />
      <el-table-column prop="is_used" label="是否已使用">
        <template #default="scope">
          <el-tag :type="scope.row.is_used ? 'danger' : 'success'">
            {{ scope.row.is_used ? '已使用' : '未使用' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="used_at" label="使用时间" />
      <el-table-column prop="expire_at" label="过期时间" />
    </el-table>
  </el-card>
</template>
<script setup lang="ts">
import {ref, onMounted} from 'vue'
import {generateRedeemCode, getRedeemCodeList} from '@/api/redeem'
import {ElMessage} from 'element-plus'
const form = ref({add_render_minutes: 10, add_storage_gb: 5})
const tableData = ref<any[]>([])
async function loadList(){
  const res = await getRedeemCodeList()
  tableData.value = res.data
}
async function genCode(){
  await generateRedeemCode(form.value)
  ElMessage.success("兑换码生成成功")
  loadList()
}
onMounted(()=>loadList())
</script>
