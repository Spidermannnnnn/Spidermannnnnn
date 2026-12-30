<script setup lang="ts">
import { computed } from 'vue'
import { Handle, Position } from '@vue-flow/core'
import type { DramaNode } from '@/types/canvas'

const props = defineProps<{
  node: DramaNode
  selected: boolean
}>()

const colorMap: Record<string, string> = {
  material: '#409eff',
  avatar: '#67c23a',
  subtitle: '#e6a23c',
  transition: '#f56c6c'
}

const color = computed(() => colorMap[props.node.data.category] || '#409eff')
</script>

<template>
  <div class="drama-node" :class="{ selected }" :style="{ borderColor: color }">
    <Handle type="target" :position="Position.Top" />

    <div class="node-header" :style="{ background: color }">
      {{ node.data.label }}
    </div>
    <div class="node-body">
      <div class="row">类型：{{ node.data.category }}</div>
      <div class="row">时长：{{ node.data.config.duration }}s</div>
    </div>

    <Handle type="source" :position="Position.Bottom" />
  </div>
</template>

<style scoped>
.drama-node {
  width: 180px;
  border: 2px solid #409eff;
  border-radius: 8px;
  background: #fff;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.08);
}
.drama-node.selected {
  box-shadow: 0 0 0 2px #409eff;
}
.node-header {
  padding: 8px 10px;
  color: #fff;
  font-weight: bold;
  font-size: 13px;
  border-radius: 6px 6px 0 0;
}
.node-body {
  padding: 10px;
  font-size: 12px;
  color: #606266;
}
.row {
  margin-bottom: 4px;
}
</style>

