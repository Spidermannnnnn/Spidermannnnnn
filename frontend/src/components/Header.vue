<template>
  <header class="page-header">
    <h2>{{ title }}</h2>
    <div class="user-info">
      <span>{{ userName }}</span>
      <button @click="logout">退出登录</button>
    </div>
  </header>
</template>
<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
const router = useRouter()
const props = defineProps(['title'])
const userName = ref('管理员')
const logout = ()=>{
  localStorage.removeItem('token')
  router.push('/login')
}
</script>
<style scoped>
.page-header {
  display:flex;
  justify-content:space-between;
  align-items:center;
  padding:12px 0;
  border-bottom:1px solid #334155;
}
.user-info button {
  margin-left:12px;
  padding:4px 10px;
}
</style>

