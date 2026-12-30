<template>
  <div class="danmaku-canvas" ref="wrapRef">
    <div
      v-for="item in danmakuList"
      :key="item.id"
      class="danmaku-item"
      :style="{
        top: item.top + 'px',
        color: item.color,
        transform: `translateX(${item.x}px)`
      }"
    >
      {{ item.text }}
    </div>
  </div>
</template>
<script setup lang="ts">
import {ref, onMounted, onUnmounted, watch} from 'vue'
import {getDanmakuHistory} from '@/api/danmaku'

interface DanmakuItem {
  id: string
  text: string
  color: string
  top: number
  x: number
  speed: number
}

const props = defineProps<{
  streamId: string
}>()

const wrapRef = ref<HTMLDivElement>()
const danmakuList = ref<DanmakuItem[]>([])
let animationId: number
let ws: WebSocket | null = null

function getRandomTop(): number {
  if (!wrapRef.value) return 20
  const h = wrapRef.value.clientHeight
  const lineCount = Math.floor(h / 32)
  const line = Math.floor(Math.random() * lineCount)
  return line * 32
}

function addDanmaku(text: string, color = "#ffffff") {
  const id = Date.now().toString() + Math.random().toString(36)
  const item: DanmakuItem = {
    id,
    text,
    color,
    top: getRandomTop(),
    x: wrapRef.value?.clientWidth ?? 800,
    speed: 1.2 + Math.random() * 1.5
  }
  danmakuList.value.push(item)
}

// 加载历史弹幕
async function loadHistory() {
  try {
    const res = await getDanmakuHistory(props.streamId, 50)
    const list = res.data
    // 历史弹幕分批释放，不要一次性全部涌出来
    list.reverse().forEach((d: any, idx: number) => {
      setTimeout(() => addDanmaku(d.text, d.color), idx * 120)
    })
  } catch(e) {
    console.error("加载历史弹幕失败", e)
  }
}

function animate() {
  const w = wrapRef.value?.clientWidth ?? 800
  for (let i = danmakuList.value.length - 1; i >= 0; i--) {
    const d = danmakuList.value[i]
    d.x -= d.speed
    if (d.x + d.text.length * 18 < 0) {
      danmakuList.value.splice(i, 1)
    }
  }
  animationId = requestAnimationFrame(animate)
}

function connectWs() {
  const token = localStorage.getItem("token") || ""
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:'
  const wsUrl = `${proto}//${location.host}/ws/danmaku/${props.streamId}?token=${token}`
  ws = new WebSocket(wsUrl)
  ws.onmessage = (ev) => {
    const msg = JSON.parse(ev.data)
    if (msg.type === 'danmaku') {
      addDanmaku(msg.text, msg.color)
    }
  }
  ws.onclose = () => {
    setTimeout(connectWs, 2000)
  }
}

onMounted(async () => {
  animate()
  await loadHistory()
  connectWs()
})
onUnmounted(() => {
  cancelAnimationFrame(animationId)
  ws?.close()
})
</script>
<style scoped>
.danmaku-canvas {
  position: absolute;
  inset: 0;
  overflow: hidden;
  pointer-events: none;
  font-size: 24px;
  font-weight: bold;
  text-shadow: 1px 1px 2px #000;
}
.danmaku-item {
  position: absolute;
  white-space: nowrap;
  will-change: transform;
}
</style>
