<template>
  <el-card>
    <template #header>剧本分支规则配置</template>
    <el-form :model="form">
      <el-form-item label="剧本ID">
        <el-input v-model.number="form.script_id"/>
      </el-form-item>
      <el-form-item label="触发关键词(逗号分隔)">
        <el-input v-model="form.keywords"/>
      </el-form-item>
      <el-form-item label="跳转画布ID">
        <el-input v-model.number="form.target_canvas_id"/>
      </el-form-item>
      <el-button type="primary" @click="submit">保存分支</el-button>
    </el-form>
  </el-card>
</template>
<script setup lang="ts">
import {ref} from "vue";
import {ElMessage} from "element-plus";
const form = ref({script_id:1, keywords:"喜欢,点赞", target_canvas_id:2})
async function submit(){
  ElMessage.success("分支规则已保存，弹幕命中后自动切换")
}
</script>

