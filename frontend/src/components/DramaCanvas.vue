<template>
  <div class="canvas-wrap">
    <div class="sidebar">
      <h3>素材节点</h3>
      <div 
        class="node-item" 
        draggable 
        @dragstart="onDragStart($event, 'avatar')"
      >
        🧑 数字人头像
      </div>
      <div 
        class="node-item" 
        draggable 
        @dragstart="onDragStart($event, 'tts')"
      >
        🔊 TTS音频
      </div>
      <div 
        class="node-item" 
        draggable 
        @dragstart="onDragStart($event, 'musetalk')"
      >
        🎬 MuseTalk渲染
      </div>
      <div class="save-name">
        <input v-model="canvasName" placeholder="画布名称" />
      </div>
      <div class="btn-group">
        <button @click="saveCanvas">保存画布</button>
        <button @click="goCanvasList">画布列表</button>
        <button @click="goTaskList">任务列表</button>
      </div>
    </div>

    <VueFlow
      v-model:nodes="nodes"
      v-model:edges="edges"
      @connect="onConnect"
      @drop="onDrop"
      @dragover="onDragOver"
      @node-click="onNodeClick"
    >
      <Controls />
      <MiniMap />
      <template #node-custom="nodeProps">
        <div class="custom-node">
          <div>{{ nodeProps.data.label }}</div>
        </div>
      </template>
    </VueFlow>

    <div class="bottom-bar">
      <button @click="submitRender" class="submit-btn">提交渲染</button>
    </div>

    <!-- 节点配置弹窗 -->
    <div v-if="showConfig" class="modal-mask" @click.self="showConfig=false">
      <div class="modal-box">
        <h4>{{ currentNode.data.label }} 配置</h4>
        <div v-if="currentNode.data.nodeType === 'avatar'">
          <label>头像上传（自动上传MinIO）</label>
          <input type="file" ref="fileRef" @change="onFileUpload" accept="image/*"/>
          <label>头像地址</label>
          <input v-model="currentNode.data.avatarUrl" readonly placeholder="上传后自动回填" />
        </div>
        <div v-if="currentNode.data.nodeType === 'tts'">
          <label>TTS台词文本</label>
          <textarea v-model="currentNode.data.text" rows="4" placeholder="输入数字人要说的台词"></textarea>
        </div>
        <div v-if="currentNode.data.nodeType === 'musetalk'">
          <label>输出分辨率</label>
          <input v-model="currentNode.data.resolution" placeholder="720*1280" />
        </div>
        <div class="btn-row">
          <button @click="showConfig=false">关闭</button>
        </div>
      </div>
    </div>

    <!-- SSE进度弹窗 -->
    <div v-if="showProgress" class="modal-mask">
      <div class="modal-box">
        <h4>渲染任务 {{ taskId }}</h4>
        <div class="progress-bar">
          <div class="progress-inner" :style="{width: progress + '%'}"></div>
        </div>
        <p>{{ progress }}%</p>
        <button v-if="progress >= 100" @click="closeProgress">完成，关闭</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, shallowRef, onMounted } from 'vue'
import { Controls } from '@vue-flow/controls'
import { MiniMap } from '@vue-flow/minimap'
import { VueFlow } from '@vue-flow/core'
import '@vue-flow/core/dist/style.css'
import '@vue-flow/controls/dist/style.css'
import '@vue-flow/minimap/dist/style.css'
import axios from '@/api/request'
import { EP } from '@/api/endpoints'
import { useRouter, useRoute } from 'vue-router'
const router = useRouter()
const route = useRoute()

const nodes = ref([])
const edges = ref([])
const canvasName = ref('未命名画布')
let dragType = ''
const fileRef = ref(null)

const nodeLabelMap = {
  avatar: "数字人头像",
  tts: "TTS音频",
  musetalk: "MuseTalk渲染"
}

const showConfig = ref(false)
const currentNode = shallowRef(null)
const showProgress = ref(false)
const taskId = ref('')
const progress = ref(0)
let eventSource = null

// 从任务/画布列表载入画布
onMounted(()=>{
  if(route.query.nodes && route.query.edges){
    nodes.value = JSON.parse(route.query.nodes)
    edges.value = JSON.parse(route.query.edges)
  }
})

const onDragStart = (e, type) => {
  dragType = type
  e.dataTransfer.effectAllowed = 'move'
}
const onDragOver = (e) => e.preventDefault()
const onDrop = (e) => {
  e.preventDefault()
  const rect = e.currentTarget.getBoundingClientRect()
  const x = e.clientX - rect.left
  const y = e.clientY - rect.top
  const newNode = {
    id: `node_${Date.now()}`,
    type: 'custom',
    position: { x, y },
    data: {
      label: nodeLabelMap[dragType],
      nodeType: dragType
    }
  }
  nodes.value.push(newNode)
}
const onConnect = (conn) => {
  edges.value.push({
    id: `e_${Date.now()}`,
    source: conn.source,
    target: conn.target
  })
}
const onNodeClick = (node) => {
  currentNode.value = node
  showConfig.value = true
}

// MinIO头像上传
const onFileUpload = async (e) => {
  const f = e.target.files[0]
  const formData = new FormData()
  formData.append('file', f)
  const res = await axios.post(EP.assetUploadAvatar(), formData, {
    headers:{'Content-Type':'multipart/form-data'}
  })
  currentNode.data.avatarUrl = res.data.url
}

// ========== 强校验逻辑 ==========
const validateNodes = () => {
  const avatarNode = nodes.value.find(n => n.data.nodeType === 'avatar')
  const ttsNode = nodes.value.find(n => n.data.nodeType === 'tts')
  const musetalkNode = nodes.value.find(n => n.data.nodeType === 'musetalk')

  // 1. 节点齐全校验
  if (!avatarNode || !ttsNode || !musetalkNode) {
    alert('❌ 缺少节点：必须包含【数字人头像】+【TTS音频】+【MuseTalk渲染】')
    return false
  }
  // 2. 必填字段校验
  if(!avatarNode.data.avatarUrl){
    alert('❌ 头像节点：必须上传图片！')
    return false
  }
  if(!ttsNode.data.text){
    alert('❌ TTS节点：必须填写台词文本！')
    return false
  }
  if(!musetalkNode.data.resolution){
    alert('❌ MuseTalk节点：必须填写分辨率！')
    return false
  }
  // 3. 连线顺序校验：头像 → TTS → MuseTalk
  const avatar2Tts = edges.value.some(e=>e.source===avatarNode.id && e.target===ttsNode.id)
  const tts2Render = edges.value.some(e=>e.source===ttsNode.id && e.target===musetalkNode.id)
  if(!avatar2Tts || !tts2Render){
    alert('❌ 连线错误！必须：头像 → TTS音频 → MuseTalk渲染')
    return false
  }
  return true
}


// 🔒 后端裸 return dict, 没有 {code,data} 这层壳 —— 三种形状都接
const _pick = (d, ...keys) => { for (const k of keys) { if (d?.[k] != null) return d[k] } return d?.data?.[keys[0]] ?? '' }
const _buildRenderBody = () => {
  const a = nodes.value.find(n => n.data.nodeType === 'avatar')
  const t = nodes.value.find(n => n.data.nodeType === 'tts')
  const m = nodes.value.find(n => n.data.nodeType === 'musetalk')
  return {
    title: canvasName.value,
    avatar_url: a?.data?.avatarUrl || '',
    text: t?.data?.text || '',
    resolution: m?.data?.resolution || '',
    canvas: { nodes: nodes.value, edges: edges.value },
  }
}
const submitRender = async () => {
  if(!validateNodes()) return
  const payload = {nodes: nodes.value, edges: edges.value}
  try {
    const res = await axios.post(EP.renderSubmit(), _buildRenderBody())
    const _tid = String(_pick(res.data,'task_id','taskId','id') || '')
      if (_tid) {
        taskId.value = _tid
      /* taskId.value = res.data.task_id // 已由 _pick 接管 */
      progress.value = 0
      showProgress.value = true
      startSSE()
    }
  } catch(err) {
    console.error(err)
    alert('❌ 提交失败，请检查后端服务是否启动')
  }
}

const saveCanvas = async () => {
  if(!canvasName.value.trim()) return alert('❌ 请填写画布名称')
  await axios.post(EP.canvasSave(), {
    title: canvasName.value,
    nodes: nodes.value,
    edges: edges.value
  })
  alert('✅ 画布保存成功！')
}
const goCanvasList = () => router.push('/canvas-list')
const goTaskList = () => router.push('/task-list')

// SSE监听进度
const startSSE = () => {
  if (eventSource) eventSource.close()
  eventSource = new EventSource(`/task/stream/${taskId.value}`)
  eventSource.onmessage = (e) => {
    const data = JSON.parse(e.data)
    progress.value = data.progress
    if (data.status === 'done') {
      eventSource.close()
    }
  }
  eventSource.onerror = (err) => {
    console.error('SSE error', err)
    eventSource.close()
  }
}

const closeProgress = () => {
  showProgress.value = false
  if (eventSource) eventSource.close()
}
</script>

<style scoped>
.canvas-wrap {
  width: 100%;
  height: 100vh;
  display: grid;
  grid-template-columns: 220px 1fr;
  grid-template-rows: 1fr 60px;
  background: #111419;
  color: #fff;
}
.sidebar {
  padding: 16px;
  background: #1b212b;
}
.node-item {
  padding:12px 14px;
  margin:8px 0;
  background:#2c3544;
  border-radius:6px;
  cursor:grab;
}
.node-item:active {
  cursor:grabbing;
}
.save-name input{width:100%;margin-top:12px;padding:6px;background:#222;border:1px solid #444;color:#fff;border-radius:4px;box-sizing:border-box;}
.btn-group{margin-top:10px;display:flex;gap:6px;flex-wrap:wrap;}
.btn-group button{padding:6px 8px;background:#2563eb;border:none;border-radius:4px;color:#fff;cursor:pointer;}
:deep(.vue-flow__container) {
  background: #161a20;
}
.bottom-bar {
  grid-column: 1 / -1;
  display: flex;
  align-items: center;
  padding: 0 20px;
  background: #1b212b;
}
.submit-btn {
  padding: 8px 20px;
  background: #2563eb;
  color: white;
  border: none;
  border-radius: 6px;
  cursor: pointer;
}
.custom-node {
  padding:8px 12px;
  background:#2563eb;
  color:#fff;
  border-radius:4px;
  border:1px solid #60a5fa;
}
.modal-mask {
  position: fixed;
  inset:0;
  background: rgba(0,0,0,0.6);
  display:flex;
  align-items:center;
  justify-content:center;
  z-index:999;
}
.modal-box {
  background:#1b212b;
  padding:20px;
  border-radius:8px;
  width:420px;
}
.modal-box h4 {margin-top:0;}
.modal-box input, .modal-box textarea {
  width:100%;
  box-sizing:border-box;
  margin:8px 0 16px;
  padding:8px;
  background:#222;
  border:1px solid #444;
  color:#fff;
  border-radius:4px;
}
.progress-bar {
  width:100%;
  height:16px;
  background:#222;
  border-radius:8px;
  overflow:hidden;
  margin:10px 0;
}
.progress-inner {
  height:100%;
  background:#2563eb;
  transition: width 0.2s;
}
.btn-row {
  display:flex;
  justify-content:flex-end;
  gap:8px;
}
</style>
