<template>
  <div v-if="needPwd" class="pwd-wrap">
    <el-card>
      <el-input v-model="inputPwd" placeholder="输入访问密码"/>
      <el-button @click="fetchShare">确认</el-button>
    </el-card>
  </div>
  <CanvasEditor v-else :readonly="readonly" :canvas-id="canvasId"/>
</template>
<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { getShareCanvas } from '@/api/canvas'
import CanvasEditor from './CanvasEditor.vue'
const route = useRoute()
const code = route.query.code as string
const needPwd = ref(false)
const inputPwd = ref("")
const canvasId = ref<number>()
const readonly = ref(true)

async function fetchShare() {
  try {
    const res = await getShareCanvas(code, inputPwd.value || undefined)
    canvasId.value = res.data.canvas.id
    readonly.value = res.data.readonly
    needPwd.value = false
  } catch(e) {
    needPwd.value = true
  }
}

onMounted(async ()=>{
  try {
    const res = await getShareCanvas(code)
    canvasId.value = res.data.canvas.id
    readonly.value = res.data.readonly
  } catch(err:any) {
    if(err.detail === "密码错误") needPwd.value = true
  }
})
</script>

