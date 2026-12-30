<template>
  <div class="canvas-page">
    <Sidebar />
    <div class="main">
      <Header title="工作流画布" />
      <div class="toolbar mt-4 flex gap-3">
        <el-button type="primary" @click="saveFlow">保存工作流</el-button>
        <el-button @click="runFlow">执行工作流</el-button>
        <el-button @click="clearNodes">清空</el-button>
      </div>
      <VueFlow
        v-model="nodes"
        v-model="edges"
        style="height:600px;margin-top:12px;background:#111"
      >
        <CustomNode />
      </VueFlow>
    </div>
  </div>
</template>
<script setup>
import {ref,onMounted} from 'vue'
import { VueFlow } from '@vue-flow/core'
import '@vue-flow/core/dist/style.css'
import Sidebar from '@/components/Sidebar.vue'
import Header from '@/components/Header.vue'
import api from '@/api'
const nodes = ref([])
const edges = ref([])
const saveFlow = async ()=>await api.post('/canvas/save',{nodes,edges})
const runFlow = async ()=>await api.post('/canvas/run',{nodes,edges})
const clearNodes = ()=>{nodes.value=[];edges.value=[]}
const loadFlow = async ()=>{
  const res = await api.get('/canvas/load')
  nodes.value = res.data.nodes
  edges.value = res.data.edges
}
onMounted(()=>loadFlow())
</script>
<style scoped>
</style>

