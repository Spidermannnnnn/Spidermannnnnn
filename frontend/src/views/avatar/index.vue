<template>
  <div class="avatar-page">
    <Sidebar />
    <div class="main">
      <Header title="数字人形象管理" />
      <div class="grid grid-cols-3 gap-4 mt-4">
        <div class="card">
          <h3>形象列表</h3>
          <div class="avatar-item" v-for="a in avatarList" :key="a.id">
            <img :src="a.cover" class="avatar-img"/>
            <div>{{a.name}}</div>
            <button @click="selectAvatar(a)">选用</button>
          </div>
        </div>
        <div class="card">
          <h3>驱动配置</h3>
          <div class="form-item">
            <label>TTS 音色</label>
            <el-select v-model="ttsVoice">
              <el-option v-for="v in voices" :key="v.voice_id" :label="v.name" :value="v.voice_id" />
            </el-select>
          </div>
          <div class="form-item">
            <label>ASR模型</label>
            <el-select v-model="asrModel">
              <el-option label="Qwen3-ASR" value="qwen3asr"/>
              <el-option label="Whisper" value="whisper"/>
            </el-select>
          </div>
          <button @click="saveAvatarCfg">保存配置</button>
        </div>
        <div class="card">
          <h3>预览</h3>
          <div class="preview-box">
            <video ref="previewVideo" controls></video>
          </div>
          <button @click="runAvatar">驱动生成</button>
        </div>
      </div>
    </div>
  </div>
</template>
<script setup>
import {ref,onMounted} from 'vue'
import Sidebar from '@/components/Sidebar.vue'
import Header from '@/components/Header.vue'
import api from '@/api'
import { getTtsVoiceList } from '@/api/tts'
const avatarList = ref([])
const voices = ref([])
const ttsVoice = ref('zh-CN-XiaoxiaoNeural')
const asrModel = ref('qwen3asr')
const loadVoices = async ()=>{
  try {
    const res = await getTtsVoiceList()
    voices.value = res?.items || []
  } catch { voices.value = [] }
}
const loadAvatar = async ()=>{
  const res = await api.get('/avatar/list')
  avatarList.value = res.data
}
const selectAvatar = ()=>{}
const saveAvatarCfg = async ()=>await api.post('/avatar/config',{ttsVoice,asrModel})
const runAvatar = async ()=>await api.post('/avatar/drive')
onMounted(()=>{ loadAvatar(); loadVoices(); })
</script>
<style scoped>
.card{background:#1e1e2e;padding:16px;border-radius:8px;color:#fff}
.avatar-img{width:80px;height:80px;border-radius:6px;object-fit:cover}
.preview-box{height:240px;background:#000}
</style>

