<template>
  <div class="danmaku-player" :style="{ height: height + 'px' }">
    <canvas ref="canvasRef" class="danmaku-canvas"></canvas>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, watch } from "vue";

const props = withDefaults(
  defineProps<{
    streamId: number | null;
    height?: number;
    trackCount?: number;
    speed?: number; // 像素/秒
    fontSize?: number;
  }>(),
  {
    height: 320,
    trackCount: 4,
    speed: 120,
    fontSize: 20,
  }
);

const emit = defineEmits<{
  (e: "danmaku", payload: any): void;
  (e: "notice", payload: { type: string; msg: string }): void;
  (e: "connect"): void;
  (e: "disconnect"): void;
}>();

const canvasRef = ref<HTMLCanvasElement | null>(null);
let canvas: HTMLCanvasElement;
let ctx: CanvasRenderingContext2D;
let rafId = 0;
let lastTs = 0;
let ws: WebSocket | null = null;

interface Dmk {
  id: number;
  text: string;
  color: string;
  emoji: string;
  track: number;
  x: number;
  width: number;
  speed: number;
  dead: boolean;
}

let danmakus: Dmk[] = [];
let uidSeq = 0;
// 每条轨道当前最后一颗弹幕的右边界（像素），用于防重叠
let trackRight: number[] = [];

function resize() {
  if (!canvas) return;
  const dpr = window.devicePixelRatio || 1;
  const w = canvasRef.value!.clientWidth;
  const h = props.height;
  canvas.width = w * dpr;
  canvas.height = h * dpr;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
}

function measure(text: string): number {
  ctx.font = `${props.fontSize}px sans-serif`;
  return ctx.measureText(text).width;
}

// 分配轨道：找一条“最后一颗弹幕已飞出左侧”的轨道；都占满则取最空闲轨道
function allocateTrack(width: number): number {
  const W = canvasRef.value!.clientWidth;
  let bestTrack = 0;
  let bestGap = -1;
  for (let t = 0; t < props.trackCount; t++) {
    const right = trackRight[t] ?? -Infinity;
    // 轨道空闲：最后一颗弹幕已完全飞出左边
    if (right < 0) return t;
    const gap = right; // 越小空间越紧张
    if (gap > bestGap) {
      bestGap = gap;
      bestTrack = t;
    }
  }
  return bestTrack;
}

function addDanmaku(payload: any) {
  const rawText = (payload.text || "").trim();
  const emoji = payload.emoji || "";
  const text = `${emoji ? emoji + " " : ""}${rawText}`;
  if (!text.trim()) return;
  const width = measure(text);
  const track = allocateTrack(width);
  const W = canvasRef.value!.clientWidth;
  const dmk: Dmk = {
    id: ++uidSeq,
    text,
    color: payload.color || "#ffffff",
    emoji: "",
    track,
    x: W,
    width,
    speed: props.speed,
    dead: false,
  };
  danmakus.push(dmk);
  trackRight[track] = W + width;
  emit("danmaku", payload);
}

function frame(ts: number) {
  if (!ctx) return;
  const dt = lastTs ? (ts - lastTs) / 1000 : 0;
  lastTs = ts;
  const W = canvasRef.value!.clientWidth;
  const H = props.height;
  ctx.clearRect(0, 0, W, H);

  const trackH = H / props.trackCount;
  for (const dmk of danmakus) {
    dmk.x -= dmk.speed * dt;
    if (dmk.x + dmk.width < 0) {
      dmk.dead = true;
      continue;
    }
    const y = dmk.track * trackH + trackH / 2 + props.fontSize / 3;
    ctx.font = `${props.fontSize}px sans-serif`;
    ctx.textBaseline = "middle";
    // 黑色描边，保证亮色背景可读
    ctx.strokeStyle = "rgba(0,0,0,0.8)";
    ctx.lineWidth = 3;
    ctx.strokeText(dmk.text, dmk.x, y);
    ctx.fillStyle = dmk.color;
    ctx.fillText(dmk.text, dmk.x, y);
  }

  // 更新轨道右边界
  for (let t = 0; t < props.trackCount; t++) {
    const row = danmakus.filter((d) => d.track === t && !d.dead);
    trackRight[t] = row.length ? Math.max(...row.map((d) => d.x + d.width)) : -Infinity;
  }
  danmakus = danmakus.filter((d) => !d.dead);
  rafId = requestAnimationFrame(frame);
}

function connect(streamId: number) {
  close();
  if (!streamId) return;
  const base = (import.meta.env.VITE_API_BASE_URL as string) || "";
  const proto = base.startsWith("https") ? "wss" : "ws";
  let host = location.host;
  if (base) {
    host = base.replace(/^https?:\/\//, "");
  }
  const url = `${proto}://${host}/api/v1/live/danmaku/${streamId}`;
  ws = new WebSocket(url);
  ws.onopen = () => emit("connect");
  ws.onmessage = (ev) => {
    try {
      const msg = JSON.parse(ev.data);
      if (msg.type === "danmaku") {
        addDanmaku(msg);
      } else if (["blocked", "rate_limit", "room_limit"].includes(msg.type)) {
        emit("notice", { type: msg.type, msg: msg.msg });
      }
    } catch {
      /* ignore */
    }
  };
  ws.onclose = () => emit("disconnect");
}

function sendDanmaku(payload: { text: string; color?: string; emoji?: string; uid?: string }) {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify(payload));
    // 弹幕上屏由服务端广播回显，避免本地与广播重复渲染
  }
}

function close() {
  if (ws) {
    ws.onclose = null;
    ws.close();
    ws = null;
  }
}

defineExpose({ addDanmaku, connect, sendDanmaku, close });

onMounted(() => {
  canvas = canvasRef.value!;
  ctx = canvas.getContext("2d")!;
  trackRight = new Array(props.trackCount).fill(-Infinity);
  resize();
  window.addEventListener("resize", resize);
  rafId = requestAnimationFrame(frame);
});

watch(
  () => props.streamId,
  (id) => {
    if (id) connect(id);
    else close();
  }
);

onBeforeUnmount(() => {
  cancelAnimationFrame(rafId);
  window.removeEventListener("resize", resize);
  close();
});
</script>

<style scoped>
.danmaku-player {
  position: relative;
  width: 100%;
  background: linear-gradient(180deg, rgba(0, 0, 0, 0.35), rgba(0, 0, 0, 0.55));
  border-radius: 8px;
  overflow: hidden;
}
.danmaku-canvas {
  width: 100%;
  height: 100%;
  display: block;
}
</style>
