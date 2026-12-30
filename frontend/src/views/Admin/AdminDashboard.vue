<template>
  <el-card title="平台全局统计">
    <el-row :gutter="16">
      <el-col :span="8">
        <el-card>
          <div class="stat-item">总用户数：{{stat.user_total}}</div>
        </el-card>
      </el-col>
      <el-col :span="8">
        <el-card>
          <div class="stat-item">总渲染任务：{{stat.task_total}}</div>
        </el-card>
      </el-col>
      <el-col :span="8">
        <el-card>
          <div class="stat-item">平台总渲染时长(分钟)：{{stat.total_render_minutes?.toFixed(2)}}</div>
        </el-card>
      </el-col>
    </el-row>
  </el-card>
</template>
<script setup lang="ts">
import {ref, onMounted} from 'vue'
import {getAdminOverview} from '@/api/dashboard'
const stat = ref<any>({})
async function load(){
  const res = await getAdminOverview()
  stat.value = res.data
}
onMounted(()=>load())
</script>
