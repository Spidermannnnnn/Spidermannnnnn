<template>
  <div style="padding:16px">
    <h2>语音转文字 ASR 任务</h2>
    <el-table :data="taskList" border stripe class="mt-4">
      <el-table-column prop="id" label="ID" width="80"/>
      <el-table-column label="状态" width="120">
        <template #default="scope">
          <el-tag :type="scope.row.status==='done'?'success':scope.row.status==='running'?'warning':'info'">
            {{ scope.row.status }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="audio_url" label="音频地址"/>
      <el-table-column prop="text" label="识别文本"/>
      <el-table-column prop="created_at" label="创建时间" width="180"/>
    </el-table>
  </div>
</template>
<script setup>
import {ref,onMounted,onUnmounted} from 'vue'
import {getAsrList} from '@/api/asr'
const taskList = ref([])
let timer = null
const load = async ()=>{
  taskList.value = await getAsrList()
}
onMounted(()=>{
  load()
  timer = setInterval(()=>load(),2500)
})
onUnmounted(()=>clearInterval(timer))
</script>
