<script setup lang="ts">
import type { DramaNode } from '@/types/canvas'

defineProps<{
  node: DramaNode | null
  readonly?: boolean
}>()

const emit = defineEmits<{
  (e: 'update', node: DramaNode): void
}>()

function update<K extends keyof DramaNodeData>(key: K, value: DramaNodeData[K]) {
  if (!node || readonly) return
  emit('update', node)
}
</script>

<template>
  <el-card class="config-panel" header="节点属性">
    <template v-if="node">
      <el-form label-width="80px" size="small" :disabled="readonly">
        <el-form-item label="名称">
          <el-input v-model="node.data.label" />
        </el-form-item>

        <el-form-item label="类型">
          <el-tag>{{ node.data.category }}</el-tag>
        </el-form-item>

        <el-form-item label="时长(秒)">
          <el-input-number v-model="node.data.config.duration" :min="0" />
        </el-form-item>

        <template v-if="node.data.category === 'material'">
          <el-form-item label="素材ID">
            <el-input v-model="node.data.config.materialId" />
          </el-form-item>
          <el-form-item label="素材类型">
            <el-select v-model="node.data.config.materialType">
              <el-option label="图片" value="image" />
              <el-option label="视频" value="video" />
              <el-option label="音频" value="audio" />
            </el-select>
          </el-form-item>
        </template>

        <template v-if="node.data.category === 'avatar'">
          <el-form-item label="数字人ID">
            <el-input v-model="node.data.config.avatarId" />
          </el-form-item>
          <el-form-item label="动作">
            <el-input v-model="node.data.config.action" />
          </el-form-item>
          <el-form-item label="台词">
            <el-input v-model="node.data.config.script" type="textarea" />
          </el-form-item>
        </template>

        <template v-if="node.data.category === 'subtitle'">
          <el-form-item label="字幕内容">
            <el-input v-model="node.data.config.text" type="textarea" />
          </el-form-item>
          <el-form-item label="字体大小">
            <el-input-number v-model="node.data.config.fontSize" />
          </el-form-item>
          <el-form-item label="颜色">
            <el-input v-model="node.data.config.color" />
          </el-form-item>
        </template>

        <template v-if="node.data.category === 'transition'">
          <el-form-item label="转场类型">
            <el-select v-model="node.data.config.transitionType">
              <el-option label="淡入淡出" value="fade" />
              <el-option label="左滑" value="slide_left" />
              <el-option label="右滑" value="slide_right" />
              <el-option label="闪白" value="flash" />
            </el-select>
          </el-form-item>
          <el-form-item label="过渡时长">
            <el-input-number v-model="node.data.config.transitionDuration" :min="0" />
          </el-form-item>
        </template>
      </el-form>
    </template>

    <el-empty v-else description="请选择节点" />
  </el-card>
</template>

<style scoped>
.config-panel {
  width: 320px;
}
</style>

