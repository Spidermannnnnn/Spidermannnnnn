<template>
  <el-card>
    <template #header>任务调度 & 租户资源隔离</template>
    <el-table :data="statList" border>
      <el-table-column prop="key" label="租户KEY"/>
      <el-table-column prop="value" label="当前任务数"/>
    </el-table>
    <el-form :model="form" style="margin-top:16px">
      <el-form-item label="租户ID">
        <el-input v-model.number="form.tenant_id"/>
      </el-form-item>
      <el-form-item label="最大并发">
        <el-input v-model.number="form.max"/>
      </el-form-item>
      <el-button type="primary" @click="save">设置限额</el-button>
    </el-form>
  </el-card>
</template>
<script setup lang="ts">
import {ref, onMounted} from "vue";
import request from "@/utils/request";
const statList = ref<any[]>([])
const form = ref({tenant_id:1, max:3})

async function loadStat(){
  const r = await request.get("/api/v1/scheduler/tenant_stat")
  statList.value = Object.entries(r.data).map(([k,v])=>({key:k,value:v}))
}
async function save(){
  await request.post("/api/v1/scheduler/set_limit", null, {params:{tenant_id:form.value.tenant_id, max_concurrent:form.value.max}})
  await loadStat()
}
onMounted(loadStat)
setInterval(loadStat,5000)
</script>

