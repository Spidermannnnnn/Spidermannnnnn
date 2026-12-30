<template>
  <el-card>
    <template #header>AI剧本生成（流式+自动入库）</template>
    <el-form :model="form">
      <el-form-item label="剧本主题">
        <el-input v-model="form.topic"/>
      </el-form-item>
      <el-form-item label="集数">
        <el-input-number v-model="form.ep_count"/>
      </el-form-item>
      <el-form-item label="风格">
        <el-select v-model="form.style">
          <el-option label="爽文" value="cool"/>
          <el-option label="甜宠" value="sweet"/>
          <el-option label="悬疑" value="mystery"/>
        </el-select>
      </el-form-item>
      <el-button type="primary" @click="gen" :loading="loading">生成剧本</el-button>
    </el-form>
    <el-divider/>
    <el-input v-model="result" type="textarea" rows="14" readonly/>
  </el-card>
</template>
<script setup lang="ts">
import {ref} from "vue";
import {ElMessage} from "element-plus";
const form = ref({topic:"",ep_count:10,style:"cool"})
const result = ref("")
const loading = ref(false)

async function gen(){
  loading.value = true
  result.value = ""
  const res = await fetch("/api/v1/script/generate",{
    method:"POST",
    headers:{"Content-Type":"application/json"},
    body:JSON.stringify(form.value)
  })
  const reader = res.body?.getReader()
  const decoder = new TextDecoder("utf-8")
  if(!reader) return
  while(true){
    const {done,value} = await reader.read()
    if(done) break
    const text = decoder.decode(value)
    result.value += text
    // 检测后端写入完成标记
    if(result.value.includes("---SCRIPT_SAVED---")){
      result.value = result.value.replace("---SCRIPT_SAVED---","")
      ElMessage.success("✅ 剧本已自动保存到剧本库！")
    }
  }
  loading.value = false
}
</script>

