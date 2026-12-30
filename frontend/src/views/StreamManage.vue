<template>
  <el-card title="直播流管理 MediaMTX">
    <div class="action-bar">
      <el-input v-model="liveTitle" placeholder="直播间标题" style="width:260px"/>
      <el-button type="primary" @click="createRoom">新建直播间</el-button>
    </div>
    <div v-if="room" class="stream-info">
      <el-alert title="stream_id: {{room.stream_id}}" type="info" />
      <el-row :gutter="10" style="margin:12px 0">
        <el-col>RTSP推流地址：<code>{{urls.rtsp_publish}}</code></el-col>
        <el-col>HLS播放：<code>{{urls.hls_play}}</code></el-col>
        <el-col>WebRTC播放：<code>{{urls.webrtc_play}}</code></el-col>
      </el-row>
      <el-button type="success" @click="startRec" :disabled="room.is_recording">开始录制</el-button>
      <el-button type="danger" @click="stopRec" :disabled="!room.is_recording">停止录制</el-button>
    </div>
  </el-card>
</template>
<script setup lang="ts">
import {ref} from 'vue'
import {createStream, getStreamUrls, startRecord, stopRecord} from '@/api/stream'
import {ElMessage} from 'element-plus'

const liveTitle = ref("AI短剧直播")
const room = ref<any>(null)
const urls = ref({rtsp_publish:"", hls_play:"", webrtc_play:""})

async function createRoom(){
  const res = await createStream(liveTitle.value)
  room.value = res.data
  const u = await getStreamUrls(room.value.stream_id)
  urls.value = u.data
  ElMessage.success("直播间创建成功")
}
async function startRec(){
  await startRecord(room.value.stream_id)
  ElMessage.success("录制开启")
  const info = await getStreamUrls(room.value.stream_id)
  urls.value = info.data
}
async function stopRec(){
  await stopRecord(room.value.stream_id)
  ElMessage.success("录制停止")
}
</script>
<style scoped>
.action-bar {display:flex;gap:10px;align-items:center;margin-bottom:12px;}
.stream-info {margin-top:12px;}
code {background:#f4f4f4;padding:2px 6px;border-radius:4px;}
</style>
