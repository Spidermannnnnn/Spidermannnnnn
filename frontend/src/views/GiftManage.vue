<template>
  <el-card title="礼物记录管理">
    <div class="filter-bar">
      <el-input v-model="streamId" placeholder="直播间streamId" style="width:260px"/>
      <el-button type="primary" @click="loadList">查询</el-button>
    </div>
    <el-table :data="tableData" border stripe>
      <el-table-column prop="id" label="ID" width="80"/>
      <el-table-column prop="stream_id" label="直播间"/>
      <el-table-column prop="username" label="送礼人"/>
      <el-table-column prop="gift_name" label="礼物"/>
      <el-table-column prop="count" label="数量"/>
      <el-table-column prop="price" label="单价"/>
      <el-table-column prop="created_at" label="时间"/>
    </el-table>
  </el-card>
</template>
<script setup lang="ts">
import {ref} from 'vue'
import {getGiftList} from '@/api/gift'
const streamId = ref('stream01')
const tableData = ref<any[]>([])
async function loadList(){
  const res = await getGiftList(streamId.value,200)
  tableData.value = res.data
}
</script>
<style scoped>
.filter-bar{display:flex;gap:10px;margin-bottom:12px;align-items:center}
</style>
