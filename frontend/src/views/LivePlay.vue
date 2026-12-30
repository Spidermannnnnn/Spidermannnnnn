<template>
  <el-card title="直播播放页">
    <div class="player-wrap">
      <div class="top-bar">
        <OnlineCount :stream-id="streamId" />
      </div>
      <video ref="videoRef" class="video" controls autoplay muted>
        <source src="rtmp://127.0.0.1/live/stream01" />
      </video>
      <DanmakuCanvas ref="danmakuCanvasRef" :stream-id="streamId" />
    </div>
    <div class="sender-wrap">
      <DanmakuSender :stream-id="streamId" />
    </div>
    <div class="gift-row">
      <GiftLike :stream-id="streamId" />
    </div>
  </el-card>
</template>
<script setup lang="ts">
import {ref} from 'vue'
import DanmakuCanvas from '@/components/DanmakuCanvas.vue'
import DanmakuSender from '@/components/DanmakuSender.vue'
import OnlineCount from '@/components/OnlineCount.vue'
import GiftLike from '@/components/GiftLike.vue'

const streamId = ref("stream01")
const videoRef = ref<HTMLVideoElement>()
const danmakuCanvasRef = ref<InstanceType<typeof DanmakuCanvas>>()
</script>
<style scoped>
.player-wrap {
  position: relative;
  width: 100%;
  max-width: 1200px;
  background: #000;
}
.top-bar {
  position: absolute;
  left: 12px;
  top:12px;
  z-index: 10;
}
.video {
  width: 100%;
  display: block;
}
.sender-wrap {
  margin-top:12px;
}
.gift-row {
  margin-top:12px;
}
</style>
