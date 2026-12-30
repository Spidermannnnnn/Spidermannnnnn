<template>
  <div class="flow-node" :style="{background: nodeCfg.color}">
    <!-- 输入端口 -->
    <div v-for="port in nodeCfg.inputs" :key="port.id" class="port port-in" :title="port.label" :data-port="port.id">
      ●
    </div>
    <div class="node-label">{{ node.label }}</div>
    <!-- 输出端口 -->
    <div v-for="port in nodeCfg.outputs" :key="port.id" class="port port-out" :title="port.label" :data-port="port.id">
      ●
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
const props = defineProps(['node'])
const node = props.node

const nodePortDef = {
  llm_script: {
    label: "LLM脚本生成",
    color: "#409eff",
    inputs: [],
    outputs: [{id: "script_out", label: "剧本文本"}]
  },
  asr: {
    label: "ASR语音识别",
    color: "#67c23a",
    inputs: [{id: "audio_in", label: "音频"}],
    outputs: [{id: "text_out", label: "识别文本"}]
  },
  tts: {
    label: "TTS语音合成",
    color: "#e6a23c",
    inputs: [{id: "text_in", label: "输入文本"}],
    outputs: [{id: "audio_out", label: "合成音频"}]
  },
  avatar: {
    label: "Avatar数字人",
    color: "#f56c6c",
    inputs: [{id: "audio_in", label: "驱动音频"}],
    outputs: [{id: "video_out", label: "数字人视频"}]
  },
  bgm_mix: {
    label: "BGM混音",
    color: "#9b59b6",
    inputs: [
      {id: "vocal_in", label: "人声轨道"},
      {id: "bgm_in", label: "BGM音频"}
    ],
    outputs: [{id: "mix_out", label: "混合音频"}]
  },
  render: {
    label: "视频渲染输出",
    color: "#1abc9c",
    inputs: [
      {id: "video_in", label: "主视频"},
      {id: "audio_in", label: "伴音"}
    ],
    outputs: [{id: "final_out", label: "成片MP4"}]
  }
}

const nodeCfg = computed(() => nodePortDef[node.data.nodeType])
</script>

<style scoped>
.flow-node {
  position: relative;
  color: white;
  padding: 10px 14px;
  border-radius: 8px;
  min-width: 130px;
  user-select: none;
}
.node-label {
  text-align: center;
  font-size: 13px;
}
.port {
  position: absolute;
  width: 14px;
  height: 14px;
  line-height:14px;
  text-align:center;
  border-radius:50%;
  background:#fff;
  color:#333;
  font-size:10px;
  cursor:crosshair;
  transform:translate(-50%, -50%);
  z-index:2;
}
.port-in {
  left:0px;
  top:50%;
}
.port-out {
  right:0px;
  top:50%;
}
</style>

