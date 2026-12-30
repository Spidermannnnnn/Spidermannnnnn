<template>
  <div class="node-card" :class="type">
    <div class="node-header">
      <span>{{ nodeDef.icon }}</span>
      <span>{{ nodeDef.label }}</span>
    </div>
    <div class="ports">
      <div class="port-group left">
        <div v-for="p in nodeDef.inputs" :key="p.name" class="port-item">
          <Handle
            type="target"
            :id="p.name"
            :position="Position.Left"
            class="port"
          />
          <span class="port-label">{{ p.label }}</span>
        </div>
      </div>
      <div class="port-group right">
        <div v-for="p in nodeDef.outputs" :key="p.name" class="port-item">
          <Handle
            type="source"
            :id="p.name"
            :position="Position.Right"
            class="port"
          />
          <span class="port-label">{{ p.label }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Handle, Position } from "@vue-flow/core";
import type { Node } from "@vue-flow/core";
import { nodeTypesDef } from "./nodeDef";

const props = defineProps<{
  data: Node["data"]
}>()
const nodeDef = nodeTypesDef.find(i => i.type === props.data.type)
</script>

<style scoped>
.node-card {
  min-width: 160px;
  background: #1f2937;
  border: 1px solid #374151;
  border-radius: 8px;
  color: #fff;
  font-size: 12px;
}
.node-header {
  padding: 6px 8px;
  background: #111827;
  border-radius: 7px 7px 0 0;
  display: flex;
  gap: 6px;
  align-items: center;
}
.ports {
  display: flex;
  justify-content: space-between;
  padding: 8px 4px;
  gap: 12px;
}
.port-item {
  display: flex;
  align-items: center;
  gap:4px;
  position:relative;
  margin:4px 0;
}
.port-label {
  white-space: nowrap;
}
:deep(.port) {
  width:10px;height:10px;
  background:#4299e1;
  border-radius:50%;
  border: 2px solid #fff;
}
</style>

