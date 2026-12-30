<!-- src/views/CustomNode.vue -->
<template>
  <div class="custom-node" :class="typeClass">
    <div class="node-label">{{ data.label }}</div>
  </div>
</template>
<script setup lang="ts">
const props = defineProps<{
  type: string
  data: any
}>()
const typeClass = computed(() => props.type)
</script>
<style scoped>
.custom-node {
  padding: 8px 12px;
  border-radius: 6px;
  font-size:13px;
  min-width:100px;
  text-align:center;
}
.custom-node.start {
  background:#e6f7ff;
  border:1px solid #1890ff;
}
.custom-node.llm {
  background:#f0f9ff;
  border:1px solid #0ea5e9;
}
.custom-node.tts {
  background:#fdf4ff;
  border:1px solid #a855f7;
}
.custom-node.render {
  background:#fff7e6;
  border:1px solid #fa8c16;
}
</style>

