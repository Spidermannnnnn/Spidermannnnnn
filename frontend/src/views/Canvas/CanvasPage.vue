<template>
  <div class="canvas-wrap">
    <div class="canvas-header">
      <h2>工作流画布</h2>
      <div class="btn-group">
        <button @click="saveFlow">保存画布</button>
        <button class="primary" @click="runFlow">执行工作流</button>
      </div>
    </div>

    <div class="canvas-body">
      <VueFlow
        :nodes="nodes"
        :edges="edges"
        @connect="onConnect"
        @drop="onDrop"
        @dragover="onDragOver"
        @node-click="onNodeClick"
        @pane-click="onPaneClick"
        class="vueflow"
      >
        <template #node-custom="{ id, data }">
          <div class="custom-node" :class="{ active: selectedId === id }">
            <div class="node-title">{{ data.label }}</div>
            <div class="node-desc">{{ data.type }}</div>
            <div class="node-brief">{{ briefOf(data) }}</div>
          </div>
        </template>
      </VueFlow>

      <!-- 左侧节点面板 -->
      <div class="node-panel">
        <div class="panel-title">节点库</div>
        <div
          v-for="item in paletteList"
          :key="item.type"
          class="node-item"
          draggable
          @dragstart="onDragStart($event, item.type)"
        >{{ item.label }}</div>
      </div>

      <!-- 右侧参数配置面板 -->
      <transition name="slide">
        <div class="config-panel" v-if="selectedNode">
          <div class="config-header">
            <span>{{ selectedNode.data.label }}</span>
            <span class="close" @click="closePanel">✕</span>
          </div>
          <div class="config-body">
            <div class="field">
              <label>节点名称</label>
              <input v-model="selectedNode.data.label" />
            </div>

            <!-- LLM 生成脚本 -->
            <template v-if="selectedNode.data.type === 'llm_script'">
              <div class="field">
                <label>模型</label>
                <select v-model="cfg.model">
                  <option value="qwen3.5">Qwen3.5</option>
                  <option value="deepseek-v3">DeepSeek-V3</option>
                  <option value="glm-4">GLM-4</option>
                </select>
              </div>
              <div class="field">
                <label>Temperature</label>
                <input type="number" step="0.1" min="0" max="2" v-model.number="cfg.temperature" />
              </div>
              <div class="field">
                <label>提示词</label>
                <textarea rows="5" v-model="cfg.prompt" placeholder="例如：生成一集都市甜宠短剧，主角两人，时长3分钟..."></textarea>
              </div>
            </template>

            <!-- 数字人驱动 -->
            <template v-else-if="selectedNode.data.type === 'avatar_drive'">
              <div class="field">
                <label>数字人形象 ID</label>
                <input v-model="cfg.avatar_id" placeholder="例如 1" />
              </div>
              <div class="field">
                <label>TTS 音色</label>
                <select v-model="cfg.tts_voice">
                  <option v-for="v in voices" :key="v.voice_id" :value="v.voice_id">{{ v.name }}</option>
                </select>
              </div>
              <div class="field">
                <label>驱动音频</label>
                <input v-model="cfg.audio_url" placeholder="素材库音频 URL" />
              </div>
            </template>

            <!-- 素材上传 -->
            <template v-else-if="selectedNode.data.type === 'asset_upload'">
              <div class="field">
                <label>素材类型</label>
                <select v-model="cfg.asset_type">
                  <option value="video">视频</option>
                  <option value="image">图片</option>
                  <option value="bgm">BGM</option>
                  <option value="asr">ASR音频</option>
                </select>
              </div>
              <div class="field">
                <label>Bucket</label>
                <input v-model="cfg.bucket" placeholder="ai-drama-asset" />
              </div>
            </template>

            <!-- 视频渲染 -->
            <template v-else-if="selectedNode.data.type === 'render'">
              <div class="field">
                <label>分辨率</label>
                <select v-model="cfg.resolution">
                  <option value="1080x1920">1080x1920 竖屏</option>
                  <option value="1920x1080">1920x1080 横屏</option>
                  <option value="720x1280">720x1280 竖屏</option>
                </select>
              </div>
              <div class="field">
                <label>帧率</label>
                <input type="number" v-model.number="cfg.fps" />
              </div>
              <div class="field">
                <label>封装格式</label>
                <select v-model="cfg.format">
                  <option value="mp4">mp4</option>
                  <option value="mov">mov</option>
                </select>
              </div>
            </template>

            <div class="config-footer">
              <button class="danger" @click="deleteNode">删除节点</button>
            </div>
          </div>
        </div>
      </transition>
    </div>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import { VueFlow, useVueFlow } from '@vue-flow/core'
import '@vue-flow/core/dist/style.css'
import { canvasApi } from '@/api/canvas'
import { getTtsVoiceList } from '@/api/tts'
import { ElMessage } from 'element-plus'

const { nodes, edges, addEdges, removeNodes, screenToFlowCoordinate } = useVueFlow()

const voices = ref<any[]>([])
const DEFAULT_VOICE = 'zh-CN-XiaoxiaoNeural'
async function loadVoices() {
  try {
    const res = await getTtsVoiceList()
    voices.value = res?.items || []
  } catch { voices.value = [] }
}
loadVoices()

const flowName = ref('默认工作流')
const selectedId = ref(null)

const paletteList = [
  { type: 'llm_script', label: 'LLM生成脚本' },
  { type: 'avatar_drive', label: '数字人驱动' },
  { type: 'asset_upload', label: '素材上传' },
  { type: 'render', label: '视频渲染' }
]

const defaultConfig = {
  llm_script: { model: 'qwen3.5', temperature: 0.7, prompt: '' },
  avatar_drive: { avatar_id: '', tts_voice: DEFAULT_VOICE, audio_url: '' },
  asset_upload: { asset_type: 'video', bucket: 'ai-drama-asset' },
  render: { resolution: '1080x1920', fps: 30, format: 'mp4' }
}

const selectedNode = computed(() => nodes.value.find(n => n.id === selectedId.value) || null)
const cfg = computed(() => {
  if (!selectedNode.value) return {}
  if (!selectedNode.value.data.config) selectedNode.value.data.config = {}
  return selectedNode.value.data.config
})

const briefOf = (data) => {
  const c = data.config || {}
  if (data.type === 'llm_script') return c.model || '-'
  if (data.type === 'avatar_drive') return c.tts_voice || '-'
  if (data.type === 'asset_upload') return c.asset_type || '-'
  if (data.type === 'render') return c.resolution || '-'
  return ''
}

const onDragStart = (event, type) => {
  event.dataTransfer.setData('application/vueflow', type)
  event.dataTransfer.effectAllowed = 'move'
}

const onDragOver = (event) => {
  event.preventDefault()
  event.dataTransfer.dropEffect = 'move'
}

const onDrop = (event) => {
  const type = event.dataTransfer.getData('application/vueflow')
  if (!type) return
  const item = paletteList.find(p => p.type === type)
  const node = {
    id: `${type}-${Date.now()}`,
    type: 'custom',
    position: screenToFlowCoordinate(event),
    data: {
      label: item.label,
      type,
      config: { ...(defaultConfig[type] || {}) }
    }
  }
  nodes.value.push(node)
  selectedId.value = node.id
}

const onConnect = (params) => {
  addEdges([params])
}

const onNodeClick = ({ node }) => {
  selectedId.value = node.id
}

const onPaneClick = () => {
  selectedId.value = null
}

const closePanel = () => {
  selectedId.value = null
}

const deleteNode = () => {
  if (!selectedNode.value) return
  removeNodes([selectedNode.value.id])
  selectedId.value = null
}

const buildPayload = () => ({
  name: flowName.value,
  nodes: nodes.value,
  edges: edges.value
})

const saveFlow = async () => {
  try {
    const res = await canvasApi.save(buildPayload())
    ElMessage.success(`保存成功 flowId: ${res.flow_id}`)
  } catch (e) {
    ElMessage.error('保存接口异常，请检查后端服务')
  }
}

const runFlow = async () => {
  try {
    const res = await canvasApi.run(buildPayload())
    ElMessage.success(`任务已提交 taskId: ${res.task_id}`)
  } catch (e) {
    ElMessage.error('执行接口异常，请检查后端服务')
  }
}
</script>

<style scoped>
.canvas-wrap { width:100%; height:100vh; display:flex; flex-direction:column; background:#0f141c; color:#fff; }
.canvas-header { height:56px; display:flex; align-items:center; justify-content:space-between; padding:0 20px; background:#181f2b; }
.btn-group { display:flex; gap:10px; }
.btn-group button { padding:8px 16px; border:none; border-radius:6px; background:#273040; color:#fff; cursor:pointer; }
.btn-group button.primary { background:#2563eb; }
.canvas-body { flex:1; position:relative; display:flex; }
.vueflow { flex:1; }

.node-panel { position:absolute; top:16px; left:16px; width:150px; background:#181f2b; padding:12px; border-radius:8px; z-index:10; }
.panel-title { font-size:13px; opacity:.6; margin-bottom:10px; }
.node-item { padding:8px 10px; margin-bottom:6px; background:#273040; border-radius:4px; cursor:grab; font-size:13px; }

.custom-node { padding:8px 12px; background:#2563eb; border-radius:8px; color:#fff; min-width:130px; border:2px solid transparent; }
.custom-node.active { border-color:#fbbf24; }
.node-title { font-weight:700; font-size:14px; }
.node-desc { font-size:11px; opacity:.75; }
.node-brief { font-size:11px; opacity:.9; margin-top:4px; }

.config-panel { position:absolute; top:0; right:0; width:320px; height:100%; background:#151c27; border-left:1px solid #22303f; display:flex; flex-direction:column; z-index:20; }
.config-header { height:48px; display:flex; align-items:center; justify-content:space-between; padding:0 14px; border-bottom:1px solid #22303f; font-weight:700; }
.config-header .close { cursor:pointer; opacity:.6; }
.config-body { flex:1; overflow-y:auto; padding:14px; }
.field { margin-bottom:14px; }
.field label { display:block; font-size:12px; opacity:.65; margin-bottom:6px; }
.field input, .field select, .field textarea { width:100%; padding:8px; background:#0f141c; border:1px solid #273040; border-radius:6px; color:#fff; box-sizing:border-box; }
.config-footer { margin-top:20px; }
.config-footer .danger { width:100%; padding:9px; background:#b91c1c; border:none; border-radius:6px; color:#fff; cursor:pointer; }

.slide-enter-active, .slide-leave-active { transition: transform .2s ease; }
.slide-enter-from, .slide-leave-to { transform: translateX(100%); }
</style>
