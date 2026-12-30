<template>
  <div class="danmaku-sender">
    <el-input
      v-model="danmakuText"
      placeholder="输入弹幕..."
      :disabled="cooling || loadingCfg || !wsReady"
      @keyup.enter="send"
    />
    <el-color-picker v-model="danmakuColor" color-format="hex" show-alpha />
    <el-button type="primary" @click="send" :disabled="cooling || loadingCfg || !wsReady">发送</el-button>
    <span v-if="cooling" class="tip">冷却中 {{coolSec}}s</span>
    <span v-if="loadingCfg" class="tip">加载配置中...</span>
    <span v-if="!wsReady" class="tip warn">弹幕连接断开</span>
  </div>
</template>
<script setup lang="ts">
import {ref, onMounted, onUnmounted} from 'vue'
import {getLiveConfig} from '@/api/live_config'

const props = defineProps<{
  streamId: string
}>()

const danmakuText = ref('')
const danmakuColor = ref('#ffffff')
const cooling = ref(false)
const coolSec = ref(0)
const loadingCfg = ref(false)
const wsReady = ref(false)
let ws: WebSocket | null = null

let userMax = 5
let userWindow = 10
const sendTimes: number[] = []

async function loadConfig() {
  loadingCfg.value = true
  try {
    const res = await getLiveConfig()
    const list = res.data
    const find = (key: string) => {
      const item = list.find((x: any) => x.key === key)
      return item ? Number(item.value) : null
    }
    userMax = find("danmaku_user_max") ?? 5
    userWindow = find("danmaku_user_window") ?? 10
  } catch (e) {
    console.error("加载限流配置失败，使用默认值", e)
  } finally {
    loadingCfg.value = false
  }
}

function connectWs() {
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:'
  const wsUrl = `${proto}//${location.host}/ws/danmaku/${props.streamId}`
  ws = new WebSocket(wsUrl)
  ws.onopen = () => {
    wsReady.value = true
  }
  ws.onclose = () => {
    wsReady.value = false
    setTimeout(connectWs, 2500)
  }
  ws.onerror = () => {
    wsReady.value = false
  }
}

function cleanOld() {
  const now = Date.now()
  const threshold = now - userWindow * 1000
  while (sendTimes.length && sendTimes[0] < threshold) {
    sendTimes.shift()
  }
}

async function send() {
  cleanOld()
  const text = danmakuText.value.trim()
  if (!text) return
  if (!ws || ws.readyState !== WebSocket.OPEN) return

  if (sendTimes.length >= userMax) {
    cooling.value = true
    const first = sendTimes[0]
    const wait = Math.ceil((first + userWindow * 1000 - Date.now()) / 1000)
    coolSec.value = wait
    const timer = setInterval(() => {
      coolSec.value -= 1
      if (coolSec.value <= 0) {
        cooling.value = false
        clearInterval(timer)
      }
    }, 1000)
    return
  }

  sendTimes.push(Date.now())
  ws.send(JSON.stringify({
    text,
    color: danmakuColor.value
  }))
  danmakuText.value = ''
}

onMounted(() => {
  loadConfig()
  connectWs()
  setInterval(loadConfig, 30000)
})
onUnmounted(() => {
  ws?.close()
})
</script>
<style scoped>
.danmaku-sender {
  display: flex;
  gap: 8px;
  align-items: center;
}
.tip {
  color: #f56c6c;
  margin-left: 8px;
}
.tip.warn {
  color: orange;
}
</style>
