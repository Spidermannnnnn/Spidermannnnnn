<template>
  <el-card>
    <template #header>
      <div class="flex justify-between items-center">
        <span>剧本镜头画布（VueFlow｜LivePortrait+BGM+SRT）</span>
        <div>
          <el-button @click="$router.push('/script-list')">剧本列表</el-button>
          <el-button @click="openLoadDialog">加载画布</el-button>
          <el-button @click="runParse">解析剧本生成镜头</el-button>
          <el-button @click="openBgmDialog">全局BGM设置</el-button>
          <el-button type="warning" @click="saveCanvas">保存画布</el-button>
          <el-button type="info" @click="exportMd">导出镜头清单</el-button>
          <el-button type="success" @click="openRenderDialog">提交渲染任务</el-button>
        </div>
      </div>
    </template>
    <el-row :gutter="16">
      <el-col :span="7">
        <el-input v-model="scriptText" type="textarea" rows="22" placeholder="粘贴剧本，或从剧本列表导入"/>
      </el-col>
      <el-col :span="17">
        <div class="flow-wrap" style="height:720px;border:1px solid #eee;border-radius:6px;">
          <VueFlow v-model="elements" :nodes-draggable="true" :connectable="false" @node-click="onNodeClick">
            <template #node="node">
              <div class="custom-node" :class="[node.data.type]">
                {{ node.data.label }}
                <div v-if="node.data.avatar_name" class="tag">数字人:{{node.data.avatar_name}}</div>
                <div v-if="node.data.voice_name" class="tag">音色:{{node.data.voice_name}}</div>
                <audio v-if="node.data.audio_url" controls style="width:100%;margin-top:4px;height:24px;">
                  <source :src="node.data.audio_url" type="audio/mpeg">
                
              </div>
            </template>
          </VueFlow>
        </div>
      </el-col>
    </el-row>
  </el-card>

  <!-- 节点配置弹窗：数字人 + TTS -->
  <el-dialog v-model="nodeConfigDialog" title="镜头配音配置" width="500px">
    <el-form :model="nodeForm" label-width="90px">
      <el-form-item label="台词文本">
        <el-input v-model="nodeForm.text" type="textarea" rows="4"/>
      </el-form-item>
      <el-form-item label="数字人">
        <el-select v-model="nodeForm.avatar_id">
          <el-option label="女主A" :value="1"/>
          <el-option label="男主B" :value="2"/>
          <el-option label="旁白形象" :value="3"/>
        </el-select>
      </el-form-item>
      <el-form-item label="音色">
        <el-select v-model="nodeForm.voice_id">
          <el-option v-for="v in voices" :key="v.voice_id" :label="v.name" :value="v.voice_id" />
        </el-select>
      </el-form-item>
      <el-form-item label="语速">
        <el-slider v-model="nodeForm.speed" :min="0.5" :max="1.5" step="0.1"/>
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="nodeConfigDialog=false">取消</el-button>
      <el-button type="primary" @click="bindNodeTTS">绑定参数并生成音频</el-button>
    </template>
  </el-dialog>

  <!-- BGM弹窗 -->
  <el-dialog v-model="bgmDialog" title="全局BGM设置" width="500px">
    <el-form :model="bgmForm" label-width="90px">
      <el-form-item label="背景音乐">
        <el-select v-model="bgmForm.bgm_id" placeholder="不使用BGM">
          <el-option label="舒缓BGM 01" :value="1"/>
          <el-option label="悬疑BGM 02" :value="2"/>
          <el-option label="轻快BGM 03" :value="3"/>
        </el-select>
      </el-form-item>
      <el-form-item label="BGM音量">
        <el-slider v-model="bgmForm.bgm_volume" :min="0.05" :max="0.4" step="0.01"/>
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="bgmDialog=false">取消</el-button>
      <el-button type="primary" @click="saveBgm">确认</el-button>
    </template>
  </el-dialog>

  <!-- 加载画布弹窗 -->
  <el-dialog v-model="loadDialog" title="加载画布" width="500px">
    <el-select v-model="selectedCanvasId" placeholder="选择画布" style="width:100%">
      <el-option v-for="item in canvasList" :key="item.id" :label="item.title" :value="item.id"/>
    </el-select>
    <template #footer>
      <el-button @click="loadDialog=false">取消</el-button>
      <el-button type="primary" @click="loadCanvas">加载</el-button>
    </template>
  </el-dialog>

  <!-- 创建渲染任务弹窗 -->
  <el-dialog v-model="renderDialog" title="新建渲染任务" width="500px">
    <el-form :model="renderForm" label-width="90px">
      <el-form-item label="任务名称">
        <el-input v-model="renderForm.title"/>
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="renderDialog=false">取消</el-button>
      <el-button type="primary" @click="submitRender">创建渲染任务</el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import {ref, onMounted} from "vue";
import {VueFlow, useVueFlow} from "@vue-flow/core";
import "@vue-flow/core/dist/style.css";
import "@vue-flow/core/dist/theme-default.css";
import request from "@/utils/request";
import { getTtsVoiceList } from "@/api/tts";
import {ElMessage, ElMessageBox} from "element-plus";
import {useRoute, useRouter} from "vue-router";
const route = useRoute();
const router = useRouter();

const voices = ref<any[]>([]);
const DEFAULT_VOICE = "zh-CN-XiaoxiaoNeural";
async function loadVoices() {
  try {
    const res = await getTtsVoiceList();
    voices.value = res?.items || [];
  } catch { voices.value = []; }
}
loadVoices();

const scriptText = ref("")
const elements = ref<any[]>([])
const canvasId = ref<number|null>(null)

const nodeConfigDialog = ref(false)
const currentNodeId = ref("")
const nodeForm = ref({
  text:"",
  avatar_id:1,
  voice_id: DEFAULT_VOICE,
  speed:1.0
})

const bgmDialog = ref(false)
const bgmForm = ref({
  bgm_id: null as number|null,
  bgm_volume: 0.18
})

const loadDialog = ref(false)
const canvasList = ref<any[]>([])
const selectedCanvasId = ref<number|null>(null)

const renderDialog = ref(false)
const renderForm = ref({title:"短剧渲染任务"})

// 解析剧本生成镜头
async function runParse(){
  if(!scriptText.value.trim()){
    ElMessage.warning("请先填入剧本内容！")
    return
  }
  const res = await request.post("/api/v1/canvas_parse/split_scene", {
    script_content: scriptText.value
  })
  elements.value = [...res.data.nodes, ...res.data.edges]
  ElMessage.success("✅ 镜头拆分完成！点击节点配置数字人TTS")
}

// 节点点击，打开配置面板
function onNodeClick(node:any){
  if(node.type === "default") return
  currentNodeId.value = node.id
  nodeForm.value.text = node.data.label || ""
  nodeConfigDialog.value = true
}

async function bindNodeTTS(){
  const res = await request.post("/api/v1/canvas_workflow/bind_tts", {
    node_id: currentNodeId.value,
    avatar_id: nodeForm.value.avatar_id,
    voice_id: nodeForm.value.voice_id,
    text: nodeForm.value.text,
    speed: nodeForm.value.speed
  })
  const node = elements.value.find(n=>n.id === currentNodeId.value)
  if(node){
    node.data.avatar_id = nodeForm.value.avatar_id
    node.data.avatar_name = nodeForm.value.avatar_id === 1 ? "女主A" : nodeForm.value.avatar_id === 2 ? "男主B" : "旁白形象"
    node.data.voice_id = nodeForm.value.voice_id
    const voiceName = voices.value.find(v => v.voice_id === nodeForm.value.voice_id)?.name || nodeForm.value.voice_id
    node.data.voice_name = voiceName
    node.data.audio_url = res.data.audio_url
  }
  nodeConfigDialog.value = false
  ElMessage.success("✅ TTS音频生成完成，卡片内可试听")
}

// 保存画布（携带BGM参数）
async function saveCanvas(){
  const flowNodes = elements.value.filter(x=>x.type !== "default")
  const flowEdges = elements.value.filter(x=>x.type === "default")
  const flowData = {nodes: flowNodes, edges: flowEdges}
  const res = await request.post("/api/v1/canvas_workflow/save", {
    canvas_id: canvasId.value,
    title: `画布_${Date.now()}`,
    script_content: scriptText.value,
    flow_data: flowData,
    bgm_id: bgmForm.value.bgm_id,
    bgm_volume: bgmForm.value.bgm_volume
  })
  canvasId.value = res.data.canvas_id
  ElMessage.success("✅ 画布保存成功")
}

async function openBgmDialog(){
  bgmDialog.value = true
}
async function saveBgm(){
  bgmDialog.value = false
  ElMessage.success("BGM参数已设置，记得保存画布")
}

// 加载画布列表弹窗
async function openLoadDialog(){
  const r = await request.get("/api/v1/canvas_workflow/list")
  canvasList.value = r.data.items
  loadDialog.value = true
}
async function loadCanvas(){
  if(!selectedCanvasId.value) return
  const res = await request.get(`/api/v1/canvas_workflow/${selectedCanvasId.value}`)
  canvasId.value = res.data.id
  scriptText.value = res.data.script_content
  bgmForm.value.bgm_id = res.data.bgm_id
  bgmForm.value.bgm_volume = res.data.bgm_volume
  const fd = res.data.flow_data
  elements.value = [...fd.nodes, ...fd.edges]
  loadDialog.value = false
  ElMessage.success("✅ 画布加载完成")
}

// 导出markdown镜头清单
async function exportMd(){
  if(!canvasId.value){
    return ElMessage.warning("请先保存画布！")
  }
  const res = await request.get(`/api/v1/canvas_workflow/${canvasId.value}/export`)
  const blob = new Blob([res.data.md], {type:"text/markdown"})
  const url = URL.createObjectURL(blob)
  const a = document.createElement("a")
  a.href = url
  a.download = "镜头清单.md"
  a.click()
  URL.revokeObjectURL(url)
  ElMessage.success("✅ 镜头清单已下载")
}

async function openRenderDialog(){
  if(!canvasId.value) return ElMessage.warning("请先保存画布！")
  renderDialog.value = true
}
async function submitRender(){
  await request.post(`/api/v1/canvas_workflow/${canvasId.value}/render`, {
    title: renderForm.value.title,
    bgm_id: bgmForm.value.bgm_id,
    bgm_volume: bgmForm.value.bgm_volume
  })
  renderDialog.value = false
  ElMessage.success("✅ 渲染任务创建成功，前往渲染任务列表查看")
}

// 从剧本列表带入剧本
if(route.query.content){
  scriptText.value = route.query.content as string
}
</script>

<style scoped>
.custom-node {
  padding: 8px 12px;
  border-radius: 6px;
  font-size:13px;
  max-width:240px;
  background:#fff;
  border:1px solid #ccc;
}
.custom-node.scene {
  background:#e6f7ff;
  border-color:#1890ff;
}
.custom-node.dialogue {
  background:#f0fff4;
  border-color:#52c41a;
}
.custom-node.desc {
  background:#fff7e6;
  border-color:#fa8c16;
}
.tag {
  margin-top:4px;
  font-size:11px;
  color:#666;
}
.flow-wrap {
  overflow:hidden;
}
</style>

