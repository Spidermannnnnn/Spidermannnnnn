<script setup lang="ts">
import type { NodeCategory } from '@/types/canvas'

const emit = defineEmits<{
  (e: 'add', category: NodeCategory): void
}>()

const items = [
  { key: 'material', label: '素材', icon: '📁' },
  { key: 'avatar', label: '数字人', icon: '🧍' },
  { key: 'subtitle', label: '字幕', icon: '💬' },
  { key: 'transition', label: '转场', icon: '✨' }
]
</script>

<template>
  <el-card class="palette" header="节点库">
    <div class="tips">点击添加节点到画布</div>

    <div class="node-list">
      <div
        v-for="item in items"
        :key="item.key"
        class="node-item"
        @click="emit('add', item.key as NodeCategory)"
      >
        <span class="icon">{{ item.icon }}</span>
        <span>{{ item.label }}</span>
      </div>
    </div>
  </el-card>
</template>

<style scoped>
.palette {
  width: 240px;
}
.tips {
  color: #909399;
  font-size: 12px;
  margin-bottom: 12px;
}
.node-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.node-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border: 1px solid #e4e7ed;
  border-radius: 6px;
  cursor: pointer;
  background: #fafafa;
  transition: all 0.2s;
}
.node-item:hover {
  border-color: #409eff;
  background: #ecf5ff;
}
.icon {
  font-size: 16px;
}
</style>

