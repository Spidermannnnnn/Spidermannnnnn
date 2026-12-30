<template>
  <el-card title="弹幕管理">
    <div class="filter-bar">
      <el-input v-model="streamId" placeholder="直播间streamId" style="width:260px"/>
      <el-button type="primary" @click="loadList">查询</el-button>
      <el-button type="danger" @click="clearAll" :disabled="!streamId">清空该直播间弹幕</el-button>
    </div>
    <el-table :data="tableData" border stripe>
      <el-table-column prop="id" label="ID" width="80"/>
      <el-table-column prop="stream_id" label="直播间ID"/>
      <el-table-column prop="username" label="发送人"/>
      <el-table-column prop="text" label="弹幕内容"/>
      <el-table-column prop="color" label="颜色">
        <template #default="scope">
          <span :style="{color:scope.row.color}">{{scope.row.color}}</span>
        </template>
      </el-table-column>
      <el-table-column prop="created_at" label="时间"/>
      <el-table-column label="操作" width="100">
        <template #default="scope">
          <el-button type="danger" link @click="handleDel(scope.row.id)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
  </el-card>
</template>
<script setup lang="ts">
import {ref} from 'vue'
import {getDanmakuHistory, delDanmaku, clearStreamDanmaku} from '@/api/danmaku'
import {ElMessage, ElMessageBox} from 'element-plus'

const streamId = ref('stream01')
const tableData = ref<any[]>([])

async function loadList(){
  if(!streamId.value) return
  const res = await getDanmakuHistory(streamId.value, 200)
  tableData.value = res.data
}
async function handleDel(id:number){
  await ElMessageBox.confirm('确定删除这条弹幕？')
  await delDanmaku(id)
  ElMessage.success('删除成功')
  loadList()
}
async function clearAll(){
  await ElMessageBox.confirm('确定清空该直播间全部弹幕？不可恢复！')
  await clearStreamDanmaku(streamId.value)
  ElMessage.success('清空完成')
  loadList()
}
</script>
<style scoped>
.filter-bar{display:flex;gap:10px;margin-bottom:12px;align-items:center}
</style>
