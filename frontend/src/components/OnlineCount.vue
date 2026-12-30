<template>
  <div class="online-wrap">
    <el-icon><User /></el-icon>
    <span>在线：{{onlineCount}} 人</span>
  </div>
</template>
<script setup lang="ts">
import {ref, onMounted, onUnmounted} from 'vue'
import { User } from '@element-plus/icons-vue'

const props = defineProps<{
  streamId: string
}>()
const onlineCount = ref(0)
let ws: WebSocket | null = null

function connectWs() {
  const token = localStorage.getItem("token") || ""
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:'
  const wsUrl = `${proto}//${location.host}/ws/online/${props.streamId}?token=${token}`
  ws = new WebSocket(wsUrl)
  ws.onmessage = (ev) => {
    const data = JSON.parse(ev.data)
    if(data.type === 'online_count'){
      onlineCount.value = data.count
    }
  }
  ws.onclose = () => {
    setTimeout(connectWs, 2500)
  }
}

onMounted(()=>{
  connectWs()
})
onUnmounted(()=>{
  ws?.close()
})
</script>
<style scoped>
.online-wrap {
  display: flex;
  align-items: center;
  gap: 6px;
  color: #fff;
  background: rgba(0,0,0,0.4);
  padding: 4px 10px;
  border-radius: 999px;
  font-size:14px;
}
</style>
