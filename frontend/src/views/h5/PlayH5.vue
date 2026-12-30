<template>
  <div class="h5-wrap">
    <video ref="video" controls autoplay playsinline webkit-playsinline style="width:100vw;max-height:80vh"/>
    <div class="danmaku-box">
      <div v-for="d in danmakuList" :key="d.id" class="danmaku">{{d.content}}</div>
    </div>
    <div class="cps-tip" v-if="cpsCode">来自推广 {{cpsCode}}</div>
  </div>
</template>
<script setup lang="ts">
import {ref, onMounted} from "vue";
import request from "@/utils/request";
const video = ref<HTMLVideoElement>()
const danmakuList = ref<any[]>([])
const cpsCode = ref("")
let ws:WebSocket|null=null

onMounted(async ()=>{
  const urlParams = new URLSearchParams(location.search)
  const cps = urlParams.get("cps")
  const scriptId = urlParams.get("script_id")
  const streamKey = urlParams.get('stream_key') ?? 'drama001'
  const res = await request.get("/api/v1/h5/play", {params:{script_id:scriptId, cps}})
  cpsCode.value = res.data.cps_link?.code
  // 弹幕ws
  const _wp = location.protocol === 'https:' ? 'wss' : 'ws'; ws = new WebSocket(`${_wp}://${location.host}/api/v1/live/danmaku/branch/${streamKey}?canvas_id=${scriptId}`)
  ws.onmessage = (ev)=>{
    const d = JSON.parse(ev.data)
    if(d.type === "danmaku"){
      danmakuList.value.push({id:Date.now(), content:d.content})
    }
  }
})
</script>
<style scoped>
.h5-wrap{margin:0;padding:0;background:#000}
.danmaku-box{position:fixed;top:0;left:0;width:100%;height:70vh;pointer-events:none;overflow:hidden}
.danmaku{position:absolute;color:#fff;font-size:16px;white-space:nowrap;animation:move 8s linear}
@keyframes move{from{transform:translateX(100vw)}to{transform:translateX(-100%)}}
.cps-tip{position:fixed;bottom:10px;left:10px;color:#fff;font-size:12px}
</style>

