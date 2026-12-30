<template>
  <el-card>
    <template #header>操作审计日志</template>
    <el-table :data="list" border>
      <el-table-column prop="id" label="ID"/>
      <el-table-column prop="user_id" label="操作人"/>
      <el-table-column prop="action" label="操作"/>
      <el-table-column prop="created_at" label="时间"/>
    </el-table>
    <el-pagination v-model:current-page="page" v-model:page-size="size" :total="total" @change="load"/>
  </el-card>
</template>
<script setup lang="ts">
import {ref, onMounted} from "vue";
import request from "@/utils/request";
const list = ref<any[]>([])
const page = ref(1)
const size = ref(10)
const total = ref(0)

async function load(){
  const r = await request.get("/api/v1/audit/log", {params:{page:page.value,size:size.value}})
  list.value = r.data.items
  total.value = r.data.total
}
onMounted(load)
</script>

