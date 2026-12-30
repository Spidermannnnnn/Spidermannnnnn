<template>
  <div class="script-edit dark-page">
    <h2>脚本编辑</h2>
    <el-input v-model="scriptContent" type="textarea" rows="12" placeholder="在这里编写短剧脚本"></el-input>
    <div style="margin-top:16px">
      <el-button type="primary">保存脚本</el-button>
    </div>
  </div>
</template>
<script setup>
import { ref } from "vue"
const scriptContent = ref("")
</script>
<style scoped>
.script-edit {
  padding:20px;
}
</style>
