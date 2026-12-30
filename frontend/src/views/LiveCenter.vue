<template>
  <div class="live-page dark-page">
    <div class="page-header">
      <h2>直播中台</h2>
      <div class="header-actions">
        <el-button type="primary" @click="onCreate">新建直播</el-button>
      </div>
    </div>
    <el-table :data="liveList" stripe border class="dark-table">
      <el-table-column prop="name" label="直播名称"/>
      <el-table-column prop="stream_key" label="StreamKey"/>
      <el-table-column prop="rtmp_publish_url" label="RTMP推流地址"/>
      <el-table-column prop="status" label="状态">
        <template #default="scope">
          <el-tag :type="scope.row.status==='running'?'success':'info'">
            {{scope.row.status==='running'?'直播中':'未开播'}}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column label="操作">
        <template #default="scope">
          <el-button link @click="copyRtmp(scope.row.rtmp_publish_url)">复制推流</el-button>
          <el-button link type="danger" @click="onStop(scope.row.id)">关闭</el-button>
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>
<script setup>
import {ref,onMounted} from 'vue'
import {getLiveList,createLive,stopLive} from '@/api/live'
import {ElMessage} from 'element-plus'
const liveList = ref([])
const load = async ()=> {
  const res = await getLiveList()
  liveList.value = Array.isArray(res) ? res : (res.items || res.list || [])
}
const onCreate = async ()=> {
  const name = `直播间 ${liveList.value.length + 1}`
  await createLive(name, null)
  ElMessage.success('直播间已创建')
  await load()
}
const onStop = async (id)=> {
  await stopLive(id)
  ElMessage.success('直播间已关闭')
  await load()
}
const copyRtmp = (u)=>{ if(u){ navigator.clipboard.writeText(u); ElMessage.success('已复制') } }
onMounted(()=> load())
</script>
<style scoped>
.dark-page{padding:16px;color:#eee}
</style>
