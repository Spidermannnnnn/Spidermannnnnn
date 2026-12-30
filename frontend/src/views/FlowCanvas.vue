<template>
  <div class="flow-canvas dark-page">
    <div class="toolbar">
      <el-button type="primary" @click="saveFlow">保存流程</el-button>
      <div class="node-palette">
        <div class="node-item" @click="addNode('avatar')">数字人节点</div>
        <div class="node-item" @click="addNode('render')">视频渲染</div>
      </div>
    </div>
    <VueFlow v-model="elements" :connect-on-click="true"/>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { VueFlow } from '@vue-flow/core'
import '@vue-flow/core/dist/style.css'

const elements = ref([])

const saveFlow = () => {
  ElMessage.success('流程保存')
  console.log(elements.value)
}

const addNode = (type) => {
  const newNode = {
    id: Date.now().toString(),
    type: 'default',
    position: { x: 100, y: 100 },
    data: { label: type }
  }
  elements.value.push(newNode)
}
</script>

<style scoped>
.flow-canvas {
  width: 100%;
  height: calc(100vh - 120px);
}
.toolbar {
  display:flex;
  gap:12px;
  align-items:center;
  padding:12px;
}
.node-palette {
  display:flex;
  gap:8px;
}
.node-item {
  padding:6px 12px;
  background:#222;
  color:#fff;
  border-radius:4px;
  cursor:pointer;
}
</style>
