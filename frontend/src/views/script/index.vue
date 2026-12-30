<template>
  <div class="script-page">
    <Sidebar />
    <div class="main">
      <Header title="短剧脚本管理" />
      <div class="toolbar flex gap-3 mt-4">
        <el-button type="primary" @click="newScript">新建脚本</el-button>
        <el-button @click="genScript">AI生成脚本</el-button>
      </div>
      <div class="grid grid-cols-2 gap-4 mt-4">
        <div class="card">
          <h3>脚本列表</h3>
          <div class="script-item" v-for="s in scriptList" :key="s.id">
            <div>{{s.title}}</div>
            <div class="ops">
              <button @click="editScript(s)">编辑</button>
              <button @click="delScript(s)">删除</button>
            </div>
          </div>
        </div>
        <div class="card">
          <h3>脚本编辑器</h3>
          <textarea v-model="currentContent" class="script-editor"></textarea>
          <div class="mt-2">
            <button @click="saveScript">保存</button>
            <button @click="runScript">渲染成片</button>
          </div>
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
const scriptList = ref([])
const currentContent = ref('')
const loadScript = async ()=>{
  const res = await api.get('/script/list')
  scriptList.value = res.data
}
const newScript = ()=>{currentContent.value=''}
const editScript = (s)=>{currentContent.value=s.content}
const saveScript = async ()=>await api.post('/script/save',{content:currentContent.value})
const genScript = async ()=>await api.post('/script/ai-gen')
const runScript = async ()=>await api.post('/script/render')
const delScript = async (s)=>await api.delete(`/script/${s.id}`)
onMounted(()=>loadScript())
</script>
<style scoped>
.card{background:#1e1e2e;padding:16px;border-radius:8px;color:#fff}
.script-editor{width:100%;height:320px;background:#111;color:#eee}
</style>

