<template>
  <div class="node-card">
    <div>数字人头像</div>
    <input v-model="data.url" placeholder="粘贴头像URL" />
  </div>
</template>
<script setup>
const props = defineProps(['data'])
</script>
<style scoped>
.node-card {
  padding: 8px;
  background: #222833;
  border: 1px solid #444;
  border-radius: 6px;
  width: 180px;
}
input {
  width: 100%;
  margin-top:4px;
  background:#111;
  color:#fff;
  border:1px solid #555;
  border-radius:4px;
}
</style>
