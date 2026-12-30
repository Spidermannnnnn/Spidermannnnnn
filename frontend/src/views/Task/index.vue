<template>
  <div class="task-page">
    <Sidebar />
    <div class="main">
      <Header title="任务队列 & 日志" />
      <el-table :data="taskList" border stripe class="mt-4">
        <el-table-column prop="id" label="ID"/>
        <el-table-column prop="type" label="任务类型"/>
        <el-table-column prop="status" label="状态"/>
        <el-table-column prop="progress" label="进度"/>
        <el-table-column prop="created_at" label="创建时间"/>
        <el-table-column label="操作">
          <template #default="scope">
            <el-button @click="retryTask(scope.row)" v-if="scope.row.status==='fail'">重试</el-button>
            <el-button @click="viewLog(scope.row)">日志</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>
  </div>
</template>
<script setup>
import {ref,onMounted} from 'vue'
import Sidebar from '@/components/Sidebar.vue'
import Header from '@/components/Header.vue'
import api from '@/api'
const taskList = ref([])
const loadTask = async ()=>{
  const res = await api.get('/task/list')
  taskList.value = res.data
}
const retryTask = async (row)=>await api.post(`/task/${row.id}/retry`)
const viewLog = async (row)=>{
  const res = await api.get(`/task/${row.id}/log`)
  console.log(res.data)
}
onMounted(()=>loadTask())
</script>

