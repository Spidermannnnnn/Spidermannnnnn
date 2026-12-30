<template>
  <div class="h5-live">
    <video controls autoplay playsinline style="width:100vw"/>
    <el-input v-model="danmakuText" placeholder="发弹幕" @keyup.enter="send"/>
  </div>
</template>
<script setup lang="ts">
import {ref, onMounted} from "vue";
import { useRoute } from "vue-router"
const route = useRoute()
const streamKey = (route.params.key ?? route.query.key ?? 'drama001') as string
const canvasId = (route.query.canvas_id ?? 1) as string
const danmakuText = ref("")
let ws:WebSocket|null=null
onMounted(()=>{
  const _wp = location.protocol === 'https:' ? 'wss' : 'ws'; ws = new WebSocket(`${_wp}://${location.host}/api/v1/live/danmaku/branch/${streamKey}?canvas_id=${canvasId}`)
})
function send(){
  ws?.send(JSON.stringify({content:danmakuText.value}))
  danmakuText.value = ""
}
</script>

