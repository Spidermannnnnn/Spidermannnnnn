<template>
  <el-card>
    <template #header>
      <div class="flex justify-between">
        <span>套餐管理</span>
        <el-button type="primary" @click="openDialog">新增套餐</el-button>
      </div>
    </template>
    <el-table :data="tableData" border>
      <el-table-column prop="id" label="ID" width="80"/>
      <el-table-column prop="name" label="套餐名称"/>
      <el-table-column prop="max_render_count" label="渲染次数上限"/>
      <el-table-column prop="max_duration" label="单条最大时长(秒)"/>
      <el-table-column prop="price" label="价格"/>
      <el-table-column prop="is_active" label="启用" :formatter="row => row.is_active ? '是' : '否'"/>
    </el-table>
    <el-dialog v-model="dialogOpen" title="新增套餐">
      <el-form :model="form">
        <el-form-item label="套餐名称">
          <el-input v-model="form.name"/>
        </el-form-item>
        <el-form-item label="渲染次数上限">
          <el-input-number v-model="form.max_render_count" :min="1"/>
        </el-form-item>
        <el-form-item label="单条最大时长">
          <el-input-number v-model="form.max_duration" :min="10"/>
        </el-form-item>
        <el-form-item label="价格">
          <el-input-number v-model="form.price" :min="0" step="0.01"/>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogOpen=false">取消</el-button>
        <el-button type="primary" @click="submit">提交</el-button>
      </template>
    </el-dialog>
  </el-card>
</template>

<script setup lang="ts">
import { ref, onMounted } from "vue";
import { ElMessage } from "element-plus";
import { getPlanList, createPlan } from "@/api/plan";
const tableData = ref<any[]>([])
const dialogOpen = ref(false)
const form = ref({
  name: "",
  max_render_count: 10,
  max_duration: 60,
  price: 99
})

async function load() {
  const res = await getPlanList()
  tableData.value = res.data.data
}
async function submit() {
  await createPlan(form.value)
  ElMessage.success("创建成功")
  dialogOpen.value = false
  await load()
}
onMounted(load)
</script>

