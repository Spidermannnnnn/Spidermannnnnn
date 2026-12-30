<template>
  <el-card>
    <template #header>数字人实时直播（LivePortrait）</template>
    <div style="display:flex;gap:20px;">
      <video ref="videoRef" autoplay playsinline style="width:480px"/>
      <div>
        <el-button @click="startRTC">启动实时驱动</el-button>
      </div>
    </div>
  </el-card>
</template>
<script setup lang="ts">
import {ref} from "vue"
const videoRef = ref<HTMLVideoElement>()
const avatarId = new URLSearchParams(location.search).get('avatar_id') ?? 'avatar01'
let ws:WebSocket|null=null
async function startRTC(){
  const _wp = location.protocol === 'https:' ? 'wss' : 'ws'; ws = new WebSocket(`${_wp}://${location.host}/api/v1/avatar/rtc?avatar_id=${avatarId}`)
  ws.onmessage = (ev)=>{
    const d = JSON.parse(ev.data)
    console.log("数字人帧", d)
  }
}
</script>

